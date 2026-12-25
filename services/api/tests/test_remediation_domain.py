from datetime import UTC, datetime, timedelta

import pytest

from app.modules.remediation.domain.model import RemediationPath

NOW = datetime(2026, 1, 5, 12, tzinfo=UTC)


def path(**changes):
    return RemediationPath("p", "a", "m", "c", None, (), 0, "active", 40, None, NOW, NOW, **changes)


def test_resolution_needs_a_proven_transfer():
    assert not path().verified(90, NOW)[1].resolved
    updated, result = path(last_transfer_score=80).verified(90, NOW)
    assert result.resolved and updated.next_review_at == NOW + timedelta(days=7)


def test_two_successes_raise_difficulty():
    updated, success = path(consecutive_successes=1).practised(80, 0, False, None, NOW)
    assert success and updated.difficulty_level == 3


def test_retention_only_after_completion():
    with pytest.raises(ValueError, match="retention_not_due"):
        path().ensure_retention_due(datetime(2026, 9, 24))


def test_severity_grows_with_errors_and_weak_accuracy_and_is_capped():
    from app.modules.remediation.domain.diagnosis import is_worth_diagnosing, severity_of

    assert severity_of(1, 60, 1) == 28
    assert severity_of(0, None, 0) == 20 and is_worth_diagnosing(20)
    assert not is_worth_diagnosing(19)
    assert severity_of(10, 10, 0) == 100


def test_a_proven_personal_strategy_overrides_the_default_one():
    from app.modules.remediation.domain.diagnosis import decide_tutoring
    from app.modules.remediation.domain.model import (
        Misconception, MisconceptionState, RemediationEvent, RemediationEventType, RootCause, TutorIntervention)

    m = Misconception("m", "a", "c", None, "k", "l", (), "apply", 80, 60, MisconceptionState.OPEN, NOW, NOW,
                      root_cause=RootCause.PROCEDURAL)
    won = RemediationEvent("e", "a", "p", "m", RemediationEventType.PRACTICE_RECORDED, NOW,
                           {"root_cause": "procedural", "intervention": "fading", "success": True})
    assert decide_tutoring(m, (won, won)).intervention is TutorIntervention.WORKED_EXAMPLE
    decision = decide_tutoring(m, (won, won, won))
    assert decision.intervention is TutorIntervention.FADING
    assert (decision.difficulty_level, decision.max_hints) == (3, 2)


def test_retention_below_the_bar_is_a_relapse():
    assert RemediationPath.is_relapse(69) and not RemediationPath.is_relapse(70)


def test_relapsed_misconception():
    from app.modules.remediation.domain.model import Misconception, MisconceptionState

    m = Misconception("m", "a", "c", None, "k", "l", (), "apply", 50, 50, MisconceptionState.OPEN, NOW, NOW)
    assert not m.is_relapsed and m.relapsed(NOW).is_relapsed
