from datetime import UTC, datetime, timedelta

import pytest

from app.modules.pilot_readiness.domain.model import PilotInvitation
from app.modules.pilot_readiness.domain.policies import consumed_invitation

NOW = datetime(2026, 1, 5, 12, tzinfo=UTC)


def test_invitation_works_once():
    used = consumed_invitation(PilotInvitation("t", "i", "student", NOW + timedelta(hours=1)), lambda: NOW)
    with pytest.raises(ValueError, match="invalid_or_expired_invitation"):
        consumed_invitation(used, lambda: NOW)
