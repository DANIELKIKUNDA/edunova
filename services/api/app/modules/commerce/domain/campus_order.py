"""Campus paid order: terms frozen at checkout time."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from app.modules.commerce.domain.commercial import renewal_period
from app.modules.commerce.domain.model import PaymentState
from app.modules.commerce.domain.payment_policy import IDEMPOTENCY_KEY_MIN_LENGTH

# A verified event still moves a payment in one of these states.
UNSETTLED_PAYMENT_STATES = (PaymentState.PENDING, PaymentState.CREATED)
# Outcomes that close the order without granting anything.
UNSUCCESSFUL_PAYMENT_STATES = (PaymentState.FAILED, PaymentState.CANCELED, PaymentState.EXPIRED)


@dataclass
class CampusPaidOrder:
    id: str
    institution_id: str
    account_id: str
    offer_code: str
    offer_revision: int
    amount_cdf: int
    seats: int
    duration_days: int
    grace_days: int
    idempotency_key: str
    payment_id: str
    license_id: str | None
    status: str
    created_at: datetime

    @property
    def is_paid(self) -> bool:
        return self.status == "succeeded"

    @property
    def is_pending(self) -> bool:
        return self.status == "pending"

    @staticmethod
    def ensure_checkout_request(idempotency_key, phone_number) -> None:
        if (not isinstance(idempotency_key, str) or not IDEMPOTENCY_KEY_MIN_LENGTH <= len(idempotency_key) <= 128
                or idempotency_key != idempotency_key.strip()):
            raise ValueError("invalid_idempotency_key")
        if not isinstance(phone_number, str) or not 6 <= len(phone_number.strip()) <= 32:
            raise ValueError("invalid_phone_number")

    def ensure_same_request(self, *, account_id, offer_code, payment, provider_name, phone_number) -> None:
        """An idempotency key never stands for a different order."""
        if (self.account_id != account_id or self.offer_code != offer_code
                or payment.provider != provider_name or payment.phone_number != phone_number.strip()):
            raise ValueError("idempotency_key_conflict")

    def license_period(self, *, now: datetime, previous_ends_at: datetime | None):
        """A renewal starts when the current term ends, never earlier than now."""
        if previous_ends_at is not None and previous_ends_at.tzinfo is None:
            previous_ends_at = previous_ends_at.replace(tzinfo=timezone.utc)
        return renewal_period(now=now, previous_ends_at=previous_ends_at,
                              duration_days=self.duration_days, grace_days=self.grace_days)


def ensure_campus_payment(payment) -> None:
    if not payment or not payment.plan_code.startswith("campus:"):
        raise ValueError("unknown_campus_payment")


def ensure_paid_amount_matches(order, payment, paid) -> None:
    """The verified amount, the frozen order and the payment must agree, in CDF."""
    if (not order or order.amount_cdf != paid.amount or paid.currency != "CDF"
            or payment.amount.amount != order.amount_cdf):
        raise ValueError("campus_payment_amount_mismatch")
