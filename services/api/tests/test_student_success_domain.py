"""Pure tests of the student success rules."""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.modules.student_success.domain.model import SuccessCase, SuccessPlan
from app.modules.student_success.domain.policies import (
    detect_signals, reassessment_outcome)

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


def test_only_four_roles_supervise_somebody_elses_action():
    from app.modules.access_control.domain.catalog import DEFAULTS, Permission as P
    assert P.SUCCESS_ACTIONS in DEFAULTS["teacher"] and P.SUCCESS_SUPERVISE in DEFAULTS["rector"] - DEFAULTS["teacher"]
    assert not DEFAULTS["student"]


def test_attendance_signal_grades_with_the_rate():
    record = SimpleNamespace(attendance_session_id="s", status="absent")
    assert detect_signals([], [record] * 2, 2, 0.0) == []
    assert detect_signals([], [record] * 3, 3, 74.0)[0][1] == "medium"
    assert detect_signals([], [record] * 3, 3, 59.0)[0][1] == "high"


def test_a_plan_improves_from_five_attendance_points():
    previous = [SimpleNamespace(published_results=0, attendance_records=3, failed_results=0, attendance_rate=60.0)]
    assert reassessment_outcome([], [], 0, 0, None) == "insufficient"
    assert reassessment_outcome(previous, [], 0, 3, 65.0) == "improved"
    assert reassessment_outcome(previous, [], 0, 3, 64.9) == "stable"


def test_only_closing_closes_a_case():
    from app.modules.student_success.domain.model import closes_case

    assert closes_case("closed") and not closes_case("resolved")
