from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from hashlib import sha256


class PaymentState(StrEnum):
    CREATED = "created"
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    EXPIRED = "expired"
    CANCELED = "canceled"
    REVERSED = "reversed"


class EntitlementState(StrEnum):
    FREE = "free"
    PREMIUM = "premium"
    EXPIRED = "expired"
    SUSPENDED = "suspended"


def is_success(state) -> bool:
    return state == PaymentState.SUCCEEDED


def is_reversal(state) -> bool:
    return state == PaymentState.REVERSED


def is_failure(state) -> bool:
    return state == PaymentState.FAILED


def is_cancellation(state) -> bool:
    return state == PaymentState.CANCELED


def is_expiry(state) -> bool:
    return state == PaymentState.EXPIRED


def success_already_settled(state) -> bool:
    """True when a success is repeated; a reversed payment never succeeds again."""
    if state == PaymentState.SUCCEEDED:
        return True
    if state == PaymentState.REVERSED:
        raise ValueError("reversed_payment_cannot_succeed")
    return False


def reversal_already_settled(state) -> bool:
    """True when a reversal is repeated; only a succeeded payment can be reversed."""
    if state == PaymentState.REVERSED:
        return True
    if state != PaymentState.SUCCEEDED:
        raise ValueError("only succeeded payment can be reversed")
    return False


def terminal_event_applies(state) -> bool:
    """A late failed, canceled or expired event never downgrades a settled payment."""
    return state not in {PaymentState.SUCCEEDED, PaymentState.REVERSED}


def renewal_anchor(current_until: datetime | None, now: datetime) -> datetime:
    """A renewal is added after the running period, never earlier than now."""
    return current_until if current_until and current_until > now else now


@dataclass(frozen=True)
class Money:
    amount: int
    currency: str = "CDF"

    def __post_init__(self) -> None:
        if self.amount <= 0:
            raise ValueError("amount must be > 0")
        if self.currency != "CDF":
            raise ValueError("EduNova pilot only accepts CDF")


@dataclass(frozen=True)
class Plan:
    code: str
    name: str
    price: Money
    kind: str = "subscription"
    duration_days: int = 30
    included_ai_credits: int = 25
    max_personal_documents: int = 100
    offline_enabled: bool = True

    def __post_init__(self) -> None:
        if self.kind not in {"subscription", "ai_pack"}:
            raise ValueError("unsupported product kind")
        if self.kind == "subscription" and self.duration_days < 1:
            raise ValueError("subscription duration_days must be >= 1")
        if self.kind == "ai_pack" and self.duration_days != 0:
            raise ValueError("ai_pack duration_days must be 0")
        if self.included_ai_credits < 0:
            raise ValueError("included_ai_credits must be >= 0")

    @property
    def is_subscription(self) -> bool:
        return self.kind == "subscription"

    @property
    def is_ai_pack(self) -> bool:
        return self.kind == "ai_pack"


@dataclass
class PaymentIntent:
    id: str
    account_id: str
    plan_code: str
    amount: Money
    phone_number: str
    idempotency_key: str
    state: PaymentState
    provider: str
    provider_reference: str | None
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    failure_reason: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)

    def mark_pending(self, provider_reference: str, now: datetime) -> None:
        if self.state not in {PaymentState.CREATED, PaymentState.PENDING}:
            return
        self.provider_reference = provider_reference
        self.state = PaymentState.PENDING
        self.updated_at = now

    def mark_succeeded(self, now: datetime) -> bool:
        if self.state == PaymentState.SUCCEEDED:
            return False
        if self.state in {PaymentState.REVERSED, PaymentState.CANCELED}:
            raise ValueError("terminal payment cannot succeed")
        self.state = PaymentState.SUCCEEDED
        self.updated_at = now
        return True

    def mark_failed(self, reason: str, now: datetime) -> None:
        if not terminal_event_applies(self.state):
            return
        self.state = PaymentState.FAILED
        self.failure_reason = reason
        self.updated_at = now

    def terminal_outcome(self, state: PaymentState, reason: str | None, now: datetime) -> "PaymentIntent":
        """The failed, canceled or expired payment an event reports.

        A copy: the stored payment only changes if the repository, under its lock,
        finds that the event still applies.
        """
        return replace(self, state=state, updated_at=now, failure_reason=reason or self.failure_reason,
                       metadata=dict(self.metadata))

    def mark_reversed(self, now: datetime) -> bool:
        if reversal_already_settled(self.state):
            return False
        self.state = PaymentState.REVERSED
        self.updated_at = now
        return True

    def ensure_same_request(self, plan_code: str, provider: str, phone_number: str) -> None:
        """An idempotency key never stands for a different checkout."""
        if self.plan_code != plan_code or self.provider != provider or self.phone_number != phone_number:
            raise ValueError("idempotency_key_conflict")

    def ensure_amount_matches(self, amount: Money) -> None:
        if self.amount != amount:
            raise ValueError("payment_amount_mismatch")

    def is_expired(self, now: datetime) -> bool:
        return now >= self.expires_at and self.state in {PaymentState.CREATED, PaymentState.PENDING}


@dataclass
class Entitlement:
    account_id: str
    premium_until: datetime | None = None
    state: EntitlementState = EntitlementState.FREE
    source_payment_id: str | None = None
    updated_at: datetime | None = None

    def is_premium(self, now: datetime) -> bool:
        return (
            self.state == EntitlementState.PREMIUM
            and self.premium_until is not None
            and self.premium_until > now
        )

    def activate(self, *, payment_id: str, duration_days: int, now: datetime) -> None:
        anchor = renewal_anchor(self.premium_until, now)
        self.premium_until = anchor + timedelta(days=duration_days)
        self.state = EntitlementState.PREMIUM
        self.source_payment_id = payment_id
        self.updated_at = now

    def follow_latest_grant(self, *, payment_id: str | None, ends_at: datetime | None, now: datetime) -> None:
        """The right follows the latest non-reversed grant; without one the account is free."""
        if ends_at is None:
            self.premium_until = None
            self.state = EntitlementState.FREE
            self.source_payment_id = None
        else:
            self.premium_until = ends_at
            self.state = EntitlementState.PREMIUM if ends_at > now else EntitlementState.EXPIRED
            self.source_payment_id = payment_id
        self.updated_at = now

    def reverse_if_source(self, *, payment_id: str, now: datetime) -> bool:
        if self.source_payment_id != payment_id:
            return False
        self.state = EntitlementState.SUSPENDED
        self.updated_at = now
        return True


@dataclass
class AiWallet:
    account_id: str
    included_balance: int = 0
    purchased_balance: int = 0
    lifetime_granted: int = 0
    lifetime_spent: int = 0
    updated_at: datetime | None = None

    @property
    def balance(self) -> int:
        return self.included_balance + self.purchased_balance

    def set_cycle_allowance(self, credits: int, now: datetime) -> None:
        if credits < 0:
            raise ValueError("credits must be >= 0")
        self.included_balance = credits
        self.lifetime_granted += credits
        self.updated_at = now

    def grant_purchased(self, credits: int, now: datetime) -> None:
        self.ensure_positive_credits(credits)
        self.credit_purchased(credits, now)

    def credit_purchased(self, credits: int, now: datetime) -> None:
        """Settlement of a paid product: the catalogue already bounds the amount (zero allowed)."""
        self.purchased_balance += credits
        self.lifetime_granted += credits
        self.updated_at = now

    @staticmethod
    def ensure_positive_credits(credits: int) -> None:
        if credits <= 0:
            raise ValueError("credits must be > 0")

    @staticmethod
    def ensure_can_spend(wallet: "AiWallet | None", credits: int) -> None:
        """An account without a wallet has nothing to spend."""
        if wallet is None or wallet.balance < credits:
            raise ValueError("insufficient_ai_credits")

    def reserve(self, credits: int, now: datetime) -> tuple[int, int]:
        """Takes included credits first and returns the (included, purchased) split."""
        included = min(self.included_balance, credits)
        purchased = credits - included
        self.included_balance -= included
        self.purchased_balance -= purchased
        self.updated_at = now
        return included, purchased

    def release(self, included: int, purchased: int, now: datetime) -> None:
        """Gives reserved credits back to the balance each came from."""
        self.included_balance += included
        self.purchased_balance += purchased
        self.updated_at = now

    def record_spent(self, credits: int, now: datetime) -> None:
        self.lifetime_spent += credits
        self.updated_at = now

    def consume(self, credits: int, now: datetime) -> None:
        self.ensure_positive_credits(credits)
        self.ensure_can_spend(self, credits)
        self.reserve(credits, now)
        self.record_spent(credits, now)


@dataclass(frozen=True)
class WebhookEvent:
    provider: str
    event_id: str
    provider_reference: str
    state: PaymentState
    amount: Money
    received_at: datetime

    @property
    def dedupe_key(self) -> str:
        raw = f"{self.provider}:{self.event_id}".encode()
        return sha256(raw).hexdigest()

    def ensure_from(self, provider_name: str) -> None:
        if self.provider != provider_name:
            raise ValueError("provider_mismatch")


@dataclass(frozen=True)
class Receipt:
    id: str
    payment_id: str
    account_id: str
    amount: Money
    issued_at: datetime
    description: str


@dataclass(frozen=True)
class EntitlementSnapshot:
    account_id: str
    premium: bool
    premium_until: datetime | None
    ai_credits_remaining: int
    issued_at: datetime
    valid_until: datetime
    revision: str

    @classmethod
    def from_state(
        cls,
        *,
        entitlement: Entitlement,
        wallet: AiWallet,
        now: datetime,
        offline_lease_hours: int = 72,
    ) -> "EntitlementSnapshot":
        premium = entitlement.is_premium(now)
        hard_expiry = entitlement.premium_until if premium else now
        lease = now + timedelta(hours=offline_lease_hours)
        valid_until = min(hard_expiry, lease) if hard_expiry else lease
        revision = sha256(
            f"{entitlement.account_id}:{entitlement.premium_until}:{wallet.balance}:{entitlement.updated_at}".encode()
        ).hexdigest()[:20]
        return cls(
            account_id=entitlement.account_id,
            premium=premium,
            premium_until=entitlement.premium_until,
            ai_credits_remaining=wallet.balance,
            issued_at=now,
            valid_until=valid_until,
            revision=revision,
        )


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class SubscriptionGrant:
    """One paid subscription right, reversible independently from later renewals."""

    id: str
    payment_id: str
    account_id: str
    duration_days: int
    granted_at: datetime
    starts_at: datetime
    ends_at: datetime
    reversed_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.duration_days <= 0:
            raise ValueError("duration_days must be > 0")
        if self.ends_at <= self.starts_at:
            raise ValueError("grant end must be after start")

    @classmethod
    def for_payment(cls, *, payment_id: str, account_id: str, duration_days: int,
                    current_until: datetime | None, now: datetime) -> "SubscriptionGrant":
        anchor = renewal_anchor(current_until, now)
        return cls(
            id=f"grant-{payment_id}", payment_id=payment_id, account_id=account_id,
            duration_days=duration_days, granted_at=now, starts_at=anchor,
            ends_at=anchor + timedelta(days=duration_days),
        )

    @property
    def active(self) -> bool:
        return self.reversed_at is None

    def reverse(self, now: datetime) -> bool:
        if self.reversed_at is not None:
            return False
        self.reversed_at = now
        return True


class AiReservationState(StrEnum):
    RESERVED = "reserved"
    COMMITTED = "committed"
    RELEASED = "released"
    EXPIRED = "expired"


@dataclass
class AiCreditReservation:
    id: str
    account_id: str
    credits: int
    included_credits: int
    purchased_credits: int
    state: AiReservationState
    created_at: datetime
    expires_at: datetime
    updated_at: datetime

    @classmethod
    def hold(cls, *, id: str, account_id: str, credits: int, split: tuple[int, int],
             now: datetime, ttl_seconds: int) -> "AiCreditReservation":
        return cls(id=id, account_id=account_id, credits=credits, included_credits=split[0],
                   purchased_credits=split[1], state=AiReservationState.RESERVED, created_at=now,
                   expires_at=now + timedelta(seconds=ttl_seconds), updated_at=now)

    @staticmethod
    def ensure_open(reservation) -> None:
        """Only a reservation still held can be committed or released."""
        if not reservation or reservation.state != AiReservationState.RESERVED:
            raise ValueError("invalid_ai_reservation")

    @staticmethod
    def has_lapsed(expires_at: datetime, now: datetime) -> bool:
        return now >= expires_at

    @staticmethod
    def ensure_not_lapsed(expires_at: datetime, now: datetime) -> None:
        """An expired hold can no longer be charged, only given back."""
        if AiCreditReservation.has_lapsed(expires_at, now):
            raise ValueError("invalid_ai_reservation")

    @staticmethod
    def already_given_back(reservation) -> bool:
        """True for a lapsed hold that was reclaimed: releasing it again credits nothing."""
        return bool(reservation) and reservation.state == AiReservationState.EXPIRED

    def __post_init__(self) -> None:
        if self.credits <= 0 or self.included_credits < 0 or self.purchased_credits < 0:
            raise ValueError("invalid_ai_reservation")
        if self.included_credits + self.purchased_credits != self.credits:
            raise ValueError("reservation_split_mismatch")
