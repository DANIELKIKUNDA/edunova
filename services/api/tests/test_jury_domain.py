from datetime import UTC, datetime
from types import SimpleNamespace as Obj

import pytest

from app.modules.jury.domain.model import JuryDecision, JurySession, JuryState
from app.modules.jury.domain.policies import deliberate, ensure_quorum

NOW = datetime(2026, 10, 8, tzinfo=UTC)


def session(state=JuryState.DRAFT):
    return JurySession('j', 'i', 'co', 'cur', 'y', 'n', 30.0, state, 1, 'a', NOW, NOW, 1)


def test_only_a_draft_with_outcomes_can_be_locked():
    with pytest.raises(ValueError, match='jury_cannot_lock_empty_or_finalized'):
        session().ensure_lockable(())
    with pytest.raises(ValueError, match='jury_session_locked'):
        session(JuryState.LOCKED).ensure_open()


def test_an_unresolved_course_defers_the_decision():
    courses = [Obj(credits=30, state='validated'), Obj(credits=5, state='enrolled')]
    assert deliberate(courses, 30) == (JuryDecision.DEFERRED, 30)
    assert deliberate(courses[:1], 30)[0] == JuryDecision.PASS


def test_quorum_requires_a_president():
    members = (Obj(voting=True, role='member'),)
    with pytest.raises(ValueError, match='jury_quorum_not_reached'):
        ensure_quorum(session(), members, lambda: (), lambda student_id: ())
