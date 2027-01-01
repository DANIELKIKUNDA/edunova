"""Scholarships and sponsors settle charges: nobody pays them a second time."""
from datetime import timedelta

import pytest

from app.runtime import runtime
from test_student_finance_phase6 import finance_student


def _paid(student_id):
    charges = runtime.student_finance_repo.charges(student_id)
    return [(c.paid_minor, c.state.value) for c in sorted(charges, key=lambda c: (c.due_on is None, str(c.due_on)))]


def test_scholarship_covers_oldest_charge_first_and_blocks_overpayment():
    a, i, app, s, r, sch, c = finance_student("allocsch")
    finance = runtime.student_finance_commands
    total = sum(x.amount_minor for x in runtime.student_finance_repo.charges(s.id))
    finance.credit(a, i.id, s.id, 120000, "CDF", "scholarship", "B-1", "bourse")

    first, second = _paid(s.id)
    assert first[1] == "paid" and first[0] + second[0] == 120000
    finance.open_cash(a, i.id, "CDF", 0)
    with pytest.raises(ValueError, match="overpayment"):
        finance.payment(a, i.id, s.id, total, "CDF", "cash", "FULL", "x")
    finance.payment(a, i.id, s.id, total - 120000, "CDF", "cash", "REST", "x")
    assert runtime.student_finance_queries.statement(a, i.id, s.id)["balance_minor"] == 0


def test_same_credit_reference_is_not_applied_twice():
    a, i, app, s, r, sch, c = finance_student("allocref")
    finance = runtime.student_finance_commands
    finance.credit(a, i.id, s.id, 1000, "CDF", "discount", "D-1", "remise")
    with pytest.raises(ValueError, match="reference_used"):
        finance.credit(a, i.id, s.id, 1000, "CDF", "discount", "D-1", "remise")


def test_one_sponsor_can_help_the_same_student_twice():
    a, i, app, s, r, sch, c = finance_student("allocsp")
    finance = runtime.student_finance_commands
    today = finance.now().date()
    agreement = finance.create_sponsor(a, i.id, "Sponsor", "SP-2", "CDF", 100000,
                                       today - timedelta(days=1), today + timedelta(days=30))
    finance.sponsor_student(a, i.id, agreement.id, s.id, 20000, "convention")
    finance.sponsor_student(a, i.id, agreement.id, s.id, 30000, "convention")
    assert sum(p for p, _ in _paid(s.id)) == 50000
