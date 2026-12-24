"""Pure domain rules of payment intents."""
from datetime import UTC, datetime, timedelta

import pytest

from app.modules.payment_gateway.domain.model import PaymentIntent, PaymentStatus
from app.modules.payment_gateway.domain.policies import callback_already_settled

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def intent(balance=1000):
    return PaymentIntent.initiate('abc', 'i', 's', 500, 'CDF', 'sandbox', '+243', 'k', balance, 'u', NOW)


def test_payment_cannot_exceed_the_balance():
    with pytest.raises(ValueError, match='payment_exceeds_student_balance'):
        intent(balance=499)


def test_a_cancelled_intent_stays_final():
    cancelled = intent().cancelled('erreur', NOW)
    with pytest.raises(ValueError, match='payment_terminal_status_conflict'):
        callback_already_settled(cancelled, 'succeeded')
    assert not cancelled.is_due_for_expiry(NOW + timedelta(hours=1))
    assert intent().is_due_for_expiry(NOW + timedelta(minutes=30))
    assert cancelled.status == PaymentStatus.CANCELLED
