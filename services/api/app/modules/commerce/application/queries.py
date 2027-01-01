"""Read side of commerce: never writes."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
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
)
from app.modules.commerce.application.checkout_results import CheckoutResult


class CommerceQueries:
    def __init__(
        self,
        *,
        payments: PaymentRepository,
        entitlements: EntitlementRepository,
        wallets: AiWalletRepository,
        receipts: ReceiptRepository,
        inbox: WebhookInbox,
        catalog: PlanCatalog,
        providers: dict[str, MobileMoneyProvider],
        settlement: CommerceSettlement,
        now: callable,
    ) -> None:
        self.payments = payments
        self.entitlements = entitlements
        self.wallets = wallets
        self.receipts = receipts
        self.inbox = inbox
        self.catalog = catalog
        self.providers = providers
        self.settlement = settlement
        self.now = now
    def snapshot(self, account_id: str) -> EntitlementSnapshot:
        now = self.now()
        return EntitlementSnapshot.from_state(
            entitlement=self.entitlements.get(account_id),
            wallet=self.wallets.get(account_id),
            now=now,
        )
