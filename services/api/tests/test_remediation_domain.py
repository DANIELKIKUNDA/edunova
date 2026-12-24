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
        path().ensure_retention_due()
