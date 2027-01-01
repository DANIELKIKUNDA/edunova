from datetime import UTC, datetime

import pytest

from app.modules.tutor.domain.model import TutorMove, TutorSession, TutorSessionState
from app.modules.tutor.domain.policies import next_move

NOW = datetime(2026, 1, 5, 12, tzinfo=UTC)


def session(**changes):
    values = dict(high_stakes=False, state=TutorSessionState.ACTIVE)
    values.update(changes)
    return TutorSession("s", "a", None, "c", "general", values["high_stakes"], values["state"], 0, 0, 1, NOW, NOW)


def test_high_stakes_without_source_abstains():
    assert next_move(session(high_stakes=True), (), (), 0, True).move == TutorMove.ABSTAIN


def test_closed_session_takes_no_turn():
    with pytest.raises(ValueError, match="tutor_session_not_active"):
        session(state=TutorSessionState.CLOSED).ensure_active()
