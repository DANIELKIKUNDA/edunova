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


def test_closed_tickets_are_immutable_and_closing_needs_resolution():
    from app.modules.platform_governance.domain.model import ensure_ticket_transition
    ensure_ticket_transition('resolved', 'closed')
    with pytest.raises(ValueError, match='closed_ticket_immutable'):
        ensure_ticket_transition('closed', 'open')
    with pytest.raises(ValueError, match='ticket_must_be_resolved_before_closing'):
        ensure_ticket_transition('open', 'closed')


def test_platform_cannot_touch_owner_memberships():
    from app.modules.platform_governance.domain.model import ensure_membership_not_protected
    with pytest.raises(ValueError, match='protected_membership'):
        ensure_membership_not_protected('rector')


# --- business values held by the domain
from app.modules.platform_governance.domain.model import INSTITUTION_CONTROL_STATES, INSTITUTION_STATES

def test_archiving_is_not_an_institution_control():
    assert set(INSTITUTION_STATES) - set(INSTITUTION_CONTROL_STATES) == {'archived'}


def test_only_an_owner_touches_owner_memberships():
    from app.modules.platform_governance.domain.model import ensure_may_change_membership, ensure_may_grant_role
    ensure_may_grant_role(PlatformRole.OWNER, PlatformRole.OWNER)
    ensure_may_change_membership(PlatformRole.PLATFORM_ADMIN, None)
    with pytest.raises(PermissionError, match='owner_role_requires_owner'):
        ensure_may_grant_role(PlatformRole.PLATFORM_ADMIN, PlatformRole.OWNER)
    with pytest.raises(PermissionError, match='owner_membership_requires_owner'):
        ensure_may_change_membership(PlatformRole.PLATFORM_ADMIN, owner())
