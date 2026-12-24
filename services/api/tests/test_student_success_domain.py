"""Pure tests of the student success rules."""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.modules.student_success.domain.model import SuccessCase, SuccessPlan

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def open_case():
    return SuccessCase.open("c", "i", "s", "academic", "low", "Trois cours en echec", "a", NOW)


def test_a_case_with_an_active_plan_cannot_close():
    with pytest.raises(ValueError, match="success_active_plan_blocks_case_closure"):
        open_case().ensure_closure_allowed("closed", object())


def test_a_plan_with_pending_actions_stays_open():
    plan = SuccessPlan.start("p", open_case(), "i", "Valider les examens", "2026-06-30", "a", NOW)
    with pytest.raises(ValueError, match="success_plan_pending_actions"):
        plan.complete([SimpleNamespace(state="pending")], "Bilan fait", NOW)
