"""Write side of commerce: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional

from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4

from app.modules.commerce.application.ports import (
    ProviderPaymentStart,
    AiWalletRepository,
    CommerceSettlement,
    EntitlementRepository,
    MobileMoneyProvider,
    PaymentRepository,
    PlanCatalog,
    ReceiptRepository,
    WebhookInbox,
)
from app.modules.commerce.domain.model import (
    EntitlementSnapshot,
    Money,
    PaymentIntent,
    PaymentState,
    Receipt,
    WebhookEvent,
    is_cancellation,
    is_expiry,
    is_failure,
    is_reversal,
    is_success,
)
from app.modules.commerce.application.checkout_results import CheckoutResult
from app.modules.commerce.domain.payment_policy import (CHECKOUT_LIFETIME,
    ensure_known_payment_reference, ensure_known_plan, ensure_phone_number_given, ensure_supported_provider,
)


class CommerceCommands:
    def __init__(self, queries, unit_of_work, *,
        payments: PaymentRepository,
        entitlements: EntitlementRepository,
        wallets: AiWalletRepository,
        receipts: ReceiptRepository,
        inbox: WebhookInbox,
        catalog: PlanCatalog,
        providers: dict[str, MobileMoneyProvider],
        settlement: CommerceSettlement,
        now: callable,) -> None:
        self.queries = queries
        self.unit_of_work = unit_of_work
        self.payments = payments
        self.entitlements = entitlements
        self.wallets = wallets
        self.receipts = receipts
        self.inbox = inbox
        self.catalog = catalog
        self.providers = providers
        self.settlement = settlement
        self.now = now
    def create_checkout(
        self,
        *,
        account_id: str,
        plan_code: str,
        phone_number: str,
        idempotency_key: str,
        provider_name: str,
    ) -> CheckoutResult:
        existing = self.payments.get_by_idempotency(account_id, idempotency_key)
        if existing:
            requested_phone = phone_number.strip()
            existing.ensure_same_request(plan_code, provider_name, requested_phone)
            return CheckoutResult(existing, existing.metadata.get("action_type", "prompt"), existing.metadata.get("action_value"), existing.metadata.get("user_message", ""))

        plan = self.catalog.get(plan_code)
        ensure_known_plan(plan)
        provider = self.providers.get(provider_name)
        ensure_supported_provider(provider)
        ensure_phone_number_given(phone_number)

        now = self.now()
        payment = PaymentIntent(
            id=str(uuid4()),
            account_id=account_id,
            plan_code=plan.code,
            amount=plan.price,
            phone_number=phone_number,
            idempotency_key=idempotency_key,
            state=PaymentState.CREATED,
            provider=provider.name,
            provider_reference=None,
            created_at=now,
            updated_at=now,
            expires_at=now + CHECKOUT_LIFETIME,
        )
        start = provider.create_payment(payment)
        payment.mark_pending(start.provider_reference, now)
        payment.metadata["action_type"] = start.action_type
        if start.action_value is not None:
            payment.metadata["action_value"] = start.action_value
        payment.metadata["user_message"] = start.user_message
        self.payments.save(payment)
        return CheckoutResult(payment, start.action_type, start.action_value, start.user_message)
    def process_webhook(self, *, provider_name: str, event: WebhookEvent) -> PaymentIntent:
        event.ensure_from(provider_name)
        if self.inbox.has_seen(event.dedupe_key):
            payment = self.payments.get_by_provider_reference(event.provider, event.provider_reference)
            ensure_known_payment_reference(payment)
            return payment

        payment = self.payments.get_by_provider_reference(event.provider, event.provider_reference)
        ensure_known_payment_reference(payment)
        payment.ensure_amount_matches(event.amount)

        now = self.now()
        if is_success(event.state):
            plan = self.catalog.get(payment.plan_code)
            ensure_known_plan(plan)
            receipt = Receipt(
                id=str(uuid4()),
                payment_id=payment.id,
                account_id=payment.account_id,
                amount=payment.amount,
                issued_at=now,
                description=(f"EduNova {plan.name} — {plan.duration_days} jours" if plan.is_subscription else f"EduNova {plan.name} — {plan.included_ai_credits} crédits IA"),
            )
            self.settlement.apply_success(payment=payment, plan=plan, receipt=receipt, event=event, now=now)
        elif is_reversal(event.state):
            self.settlement.apply_reversal(payment=payment, event=event, now=now)
        elif is_failure(event.state):
            payment.mark_failed("provider_failed", now)
            self.settlement.apply_terminal(payment=payment, event=event, now=now)
        elif is_cancellation(event.state):
            payment.state = PaymentState.CANCELED
            payment.updated_at = now
            self.settlement.apply_terminal(payment=payment, event=event, now=now)
        elif is_expiry(event.state):
            payment.state = PaymentState.EXPIRED
            payment.updated_at = now
            self.settlement.apply_terminal(payment=payment, event=event, now=now)
        return self.payments.get(payment.id) or payment
    def consume_ai_credits(self, *, account_id: str, credits: int) -> int:
        return self.settlement.consume_ai_credits(account_id=account_id, credits=credits, now=self.now())
    def reserve_ai_credits(self, *, account_id: str, credits: int):
        return self.settlement.reserve_ai_credits(account_id=account_id, credits=credits, now=self.now())
    def commit_ai_reservation(self, reservation_id: str) -> int:
        return self.settlement.commit_ai_reservation(reservation_id=reservation_id, now=self.now())
    def release_ai_reservation(self, reservation_id: str) -> int:
        return self.settlement.release_ai_reservation(reservation_id=reservation_id, now=self.now())
    def expire_stale_checkouts(self, *, limit: int = 100) -> int:
        now = self.now()
        expired = self.payments.list_open_expired(now, limit)
        for payment in expired:
            payment.state = PaymentState.EXPIRED
            payment.updated_at = now
            payment.failure_reason = "checkout_expired"
            self.payments.save(payment)
        return len(expired)
