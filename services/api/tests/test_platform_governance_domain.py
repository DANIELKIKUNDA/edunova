"""Pure domain rules of platform governance."""
from datetime import UTC, datetime

import pytest

from app.modules.platform_governance.domain.model import PlatformMembership, PlatformRole

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def owner():
    return PlatformMembership.granted('a', PlatformRole.OWNER, 'a', None, NOW)


def test_first_grant_refuses_an_expected_version():
    with pytest.raises(ValueError, match='unexpected_version'):
        PlatformMembership.granted('a', PlatformRole.OWNER, 'a', 1, NOW)


def test_owner_cannot_leave_the_platform_without_owner():
    with pytest.raises(ValueError, match='owner_cannot_self_demote'):
        owner().reassigned(PlatformRole.READ_ONLY_ANALYST, 'a', 1, lambda: 2, NOW)
    with pytest.raises(ValueError, match='last_owner_must_remain'):
        owner().deactivated('b', lambda: 1, NOW)
    assert owner().deactivated('b', lambda: 2, NOW).row_version == 2
