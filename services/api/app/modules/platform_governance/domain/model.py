from __future__ import annotations
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

class PlatformRole(StrEnum):
    OWNER='owner'
    PLATFORM_ADMIN='platform_admin'
    FINANCE_COMMERCIAL='finance_commercial'
    CONTENT_EDITORIAL='content_editorial'
    SUPPORT_OPERATOR='support_operator'
    SECURITY_AUDIT='security_audit'
    READ_ONLY_ANALYST='read_only_analyst'

PERMISSIONS={
 PlatformRole.OWNER:frozenset({'platform.roles.manage','platform.dashboard.owner','platform.institutions.read','platform.institutions.manage','platform.assignments.manage','platform.commerce.read','platform.security.read','platform.content.read','platform.support.read','platform.analytics.read','platform.audit.read','platform.support.manage'}),
 PlatformRole.PLATFORM_ADMIN:frozenset({'platform.dashboard.admin','platform.institutions.read','platform.institutions.manage','platform.assignments.manage','platform.support.read','platform.support.manage','platform.analytics.read'}),
 PlatformRole.FINANCE_COMMERCIAL:frozenset({'platform.dashboard.finance','platform.commerce.read','platform.commerce.manage','platform.analytics.read'}),
 PlatformRole.CONTENT_EDITORIAL:frozenset({'platform.dashboard.editorial','platform.content.read','platform.content.manage'}),
 PlatformRole.SUPPORT_OPERATOR:frozenset({'platform.dashboard.support','platform.support.read','platform.support.manage','platform.institutions.read'}),
 PlatformRole.SECURITY_AUDIT:frozenset({'platform.dashboard.security','platform.security.read','platform.security.manage','platform.audit.read'}),
 PlatformRole.READ_ONLY_ANALYST:frozenset({'platform.dashboard.analytics','platform.analytics.read'}),
}

@dataclass(frozen=True)
class PlatformMembership:
    account_id:str
    role:PlatformRole
    active:bool
    row_version:int
    granted_by:str
    created_at:datetime
    updated_at:datetime

    @property
    def permissions(self)->frozenset[str]: return PERMISSIONS[self.role]

    @classmethod
    def granted(cls, account_id: str, role: PlatformRole, granted_by: str,
                expected_version: int | None, now: datetime) -> 'PlatformMembership':
        """A first grant has no previous version to protect."""
        if expected_version is not None:
            raise ValueError('unexpected_version')
        return cls(account_id, role, True, 1, granted_by, now, now)

    def reassigned(self, role: PlatformRole, granted_by: str, expected_version: int | None,
                   owner_count: Callable[[], int], now: datetime) -> 'PlatformMembership':
        """Owners cannot demote themselves and the platform always keeps one."""
        if expected_version is None:
            raise ValueError('expected_version_required')
        demotes_owner = self.active and self.role == PlatformRole.OWNER and role != PlatformRole.OWNER
        if demotes_owner and granted_by == self.account_id:
            raise ValueError('owner_cannot_self_demote')
        if demotes_owner and owner_count() <= 1:
            raise ValueError('last_owner_must_remain')
        return replace(self, role=role, active=True, row_version=self.row_version + 1,
                       granted_by=granted_by, updated_at=now)

    def deactivated(self, actor_id: str, owner_count: Callable[[], int],
                    now: datetime) -> 'PlatformMembership':
        if self.role == PlatformRole.OWNER and actor_id == self.account_id:
            raise ValueError('owner_cannot_self_deactivate')
        if self.active and self.role == PlatformRole.OWNER and owner_count() <= 1:
            raise ValueError('last_owner_must_remain')
        return replace(self, active=False, row_version=self.row_version + 1, updated_at=now)


def ensure_may_grant_role(actor_role: PlatformRole, role: PlatformRole) -> None:
    """Only an owner makes another owner."""
    if role == PlatformRole.OWNER and actor_role != PlatformRole.OWNER:
        raise PermissionError('owner_role_requires_owner')


def ensure_may_change_membership(actor_role: PlatformRole, current: 'PlatformMembership | None') -> None:
    """An owner membership is changed by an owner only."""
    if current and current.role == PlatformRole.OWNER and actor_role != PlatformRole.OWNER:
        raise PermissionError('owner_membership_requires_owner')


# Central operations ------------------------------------------------------------

# The only institution roles the platform may grant, change or revoke.
INSTITUTION_ADMIN_ROLES = ('admin', 'academic_admin', 'faculty_admin')
TICKET_PRIORITIES = ('low', 'normal', 'high', 'critical')
TICKET_STATES = ('open', 'in_progress', 'resolved', 'closed')
NEW_TICKET_STATE = 'open'
INSTITUTION_STATES = ('active', 'suspended', 'archived')
# Archiving is not reachable from the institution control.
INSTITUTION_CONTROL_STATES = ('active', 'suspended')
_SUPPORT_ASSIGNEE_ROLES = (PlatformRole.OWNER, PlatformRole.PLATFORM_ADMIN, PlatformRole.SUPPORT_OPERATOR)


def ensure_institution_admin_role(role: str) -> None:
    if role not in INSTITUTION_ADMIN_ROLES:
        raise ValueError('invalid_admin_role')


def ensure_institution_accepts_assignments(state: str) -> None:
    if state != 'active':
        raise ValueError('institution_not_active')


def ensure_account_assignable(account_state: str | None) -> None:
    if account_state != 'active':
        raise ValueError('account_not_active')


def ensure_membership_not_protected(current_role: str) -> None:
    """Owners, rectors and non-administrators are out of the platform's reach."""
    if current_role not in INSTITUTION_ADMIN_ROLES:
        raise ValueError('protected_membership')


def ensure_ticket_priority(priority: str) -> None:
    if priority not in TICKET_PRIORITIES:
        raise ValueError('invalid_priority')


def ensure_ticket_state(state: str) -> None:
    if state not in TICKET_STATES:
        raise ValueError('invalid_ticket_state')


def ensure_ticket_transition(current: str, requested: str) -> None:
    if current == 'closed' and requested != 'closed':
        raise ValueError('closed_ticket_immutable')
    if requested == 'closed' and current not in ('resolved', 'closed'):
        raise ValueError('ticket_must_be_resolved_before_closing')


def ensure_assignee_account_active(account_state: str | None) -> None:
    if account_state != 'active':
        raise ValueError('assignee_not_active')


def ensure_assignee_handles_support(active: bool, role: str | None) -> None:
    if not active or role not in _SUPPORT_ASSIGNEE_ROLES:
        raise ValueError('assignee_not_support_operator')


def ensure_institution_can_change_state(current_state: str) -> None:
    """Archiving is final."""
    if current_state == 'archived':
        raise ValueError('archived_institution_cannot_be_reactivated')
