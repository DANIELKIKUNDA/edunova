"""Results returned by the commerce use cases."""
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



@dataclass(frozen=True)
class CheckoutResult:
    payment: PaymentIntent
    action_type: str
    action_value: str | None
    user_message: str
