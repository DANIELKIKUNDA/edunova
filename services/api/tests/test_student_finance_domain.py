"""Pure tests of the student finance rules."""
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

from app.modules.student_finance.domain.model import ChargeState, SponsorAgreement
from app.modules.student_finance.domain.policies import allocate_payment, allocate_payment_by_due_date, schedule_installments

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


def test_a_posted_payment_settles_the_earliest_due_date_first():
    def dated(identifier, due):
        return SimpleNamespace(currency="CDF", state=ChargeState.OPEN, amount_minor=100, paid_minor=0,
                               due_on=due, created_at=NOW, id=identifier)
    late, early = dated("a", date(2026, 3, 1)), dated("b", date(2026, 2, 1))
    assert allocate_payment_by_due_date([late, early], 150, "CDF") == [(early, 100), (late, 50)]
    with pytest.raises(ValueError, match="finance_no_open_charges"):
        allocate_payment_by_due_date([], 1, "CDF")
    with pytest.raises(ValueError, match="finance_allocation_incomplete"):
        allocate_payment_by_due_date([late], -1, "CDF")


def test_balances_age_by_days_past_due():
    from datetime import date, timedelta
    from types import SimpleNamespace
    from app.modules.student_finance.domain.policies import aged_balances
    today = date(2026, 6, 30)
    charges = [SimpleNamespace(amount_minor=10, paid_minor=0, due_on=None if d is None else today - timedelta(days=d))
               for d in (None, 30, 31, 90, 91)]
    assert aged_balances(charges, today) == {'current': 10, '1_30': 10, '31_60': 10, '61_90': 10, '90_plus': 10}


def test_only_a_paid_charge_is_fully_paid():
    from app.modules.student_finance.domain.model import StudentCharge
    assert [s for s in ChargeState if StudentCharge.is_fully_paid.fget(SimpleNamespace(state=s))] == [ChargeState.PAID]
