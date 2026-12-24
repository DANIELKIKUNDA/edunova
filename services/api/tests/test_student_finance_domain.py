"""Pure tests of the student finance rules."""
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

from app.modules.student_finance.domain.model import ChargeState, SponsorAgreement
from app.modules.student_finance.domain.policies import allocate_payment, schedule_installments

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def charge(amount, paid=0, state=ChargeState.OPEN):
    return SimpleNamespace(currency="CDF", state=state, amount_minor=amount, paid_minor=paid)


def test_a_payment_fills_charges_in_order_and_never_overpays():
    first, second = charge(100, 40, ChargeState.PARTIAL), charge(100)
    assert allocate_payment([first, second], 90, "CDF") == [(first, 60), (second, 30)]
    with pytest.raises(ValueError, match="finance_overpayment_requires_explicit_credit_policy"):
        allocate_payment([first, second], 161, "CDF")


def test_installments_must_add_up_to_what_is_owed():
    with pytest.raises(ValueError, match="finance_payment_plan_total_mismatch"):
        schedule_installments([(1, 50, date(2026, 2, 1))], [charge(100)], lambda: "id")


def test_a_sponsor_never_exceeds_its_ceiling():
    sponsor = SponsorAgreement.agree("s", "i", "ONG", "REF", "USD", 100, date(2026, 1, 1),
                                     date(2026, 12, 31), "actor", NOW)
    with pytest.raises(ValueError, match="finance_sponsor_ceiling_exceeded"):
        sponsor.consume(80).ensure_can_cover(21, "note")
