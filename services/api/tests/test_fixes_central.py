"""Fixes found while the others were being made."""
from datetime import UTC, date, datetime, timedelta, timezone
from types import SimpleNamespace

from app.modules.student_finance.domain.policies import aged_balances
from app.modules.trust_governance.infrastructure.sqlalchemy_repo import _utc


def test_ledger_times_are_read_back_in_utc():
    lubumbashi = datetime(2026, 12, 24, 14, 0, tzinfo=timezone(timedelta(hours=2)))
    assert _utc(lubumbashi).isoformat() == '2026-12-24T12:00:00+00:00'
    assert _utc(datetime(2026, 12, 24, 12, 0)).tzinfo == UTC


def test_a_void_charge_is_not_owed():
    charge = SimpleNamespace(amount_minor=1000, paid_minor=0, due_on=None, state='void')
    assert sum(aged_balances([charge], date(2026, 12, 24)).values()) == 0
