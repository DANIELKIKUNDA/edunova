"""Pure tests of the learning experience rules."""
from datetime import datetime, timezone

import pytest

from app.modules.learning_experience.domain.model import ExamPlan, SessionState, StudyMode, StudySession

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_a_completed_session_cannot_resume():
    session = StudySession.start("s", "a", "c", None, StudyMode.READ, None, NOW, current=None)
    done = session.apply("complete", NOW, active_seconds=9999, last_position=None)
    assert done.state == SessionState.COMPLETED and done.active_seconds == 7200
    with pytest.raises(ValueError, match="invalid_session_transition"):
        done.apply("resume", NOW, active_seconds=0, last_position=None)


def test_an_exam_plan_targets_a_future_exam():
    with pytest.raises(ValueError, match="exam_must_be_future"):
        ExamPlan.schedule("p", "a", "Examen", NOW, 60, ("c",), NOW)
