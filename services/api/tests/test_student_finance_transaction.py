"""Money commands are all or nothing, and hold under concurrency on PostgreSQL."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import os

import pytest

from app.runtime import runtime
from test_student_finance_phase6 import finance_student


def _state(student_id):
    repo = runtime.student_finance_repo
    return ([(c.paid_minor, c.state) for c in repo.charges(student_id)], len(repo.ledger(student_id)))


def test_failed_refund_changes_nothing(monkeypatch):
    a, i, app, s, r, sch, c = finance_student("uowrefund")
    finance = runtime.student_finance_commands
    finance.open_cash(a, i.id, "CDF", 0)
    receipt = finance.payment(a, i.id, s.id, 150000, "CDF", "cash", "UOW-R", "x")
    before = _state(s.id)

    def boom(*args, **kwargs):
        raise RuntimeError("panne")

    with monkeypatch.context() as broken:
        broken.setattr(runtime.student_finance_repo, "reverse_receipt", boom)
        with pytest.raises(RuntimeError, match="panne"):
            finance.refund(a, i.id, receipt.id, "erreur de compte")

    assert _state(s.id) == before
    assert finance.refund(a, i.id, receipt.id, "erreur de compte").reversed


@pytest.mark.skipif(not os.getenv("PHASE21_POSTGRES_URL"), reason="needs PostgreSQL row locks")
def test_concurrent_sponsorships_cannot_exceed_the_ceiling():
    a, i, app, s, r, sch, c = finance_student("uowsponsor")
    finance = runtime.student_finance_commands
    today = finance.now().date()
    agreement = finance.create_sponsor(a, i.id, "Sponsor", "SP-RACE", "CDF", 100000,
                                       today - timedelta(days=1), today + timedelta(days=30))

    def apply(_):
        try:
            finance.sponsor_student(a, i.id, agreement.id, s.id, 60000, "convention")
            return 1
        except ValueError:
            return 0

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(apply, range(4))) == 1
    assert runtime.student_finance_repo.sponsor(agreement.id).used_minor == 60000
