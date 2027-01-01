"""Roles as an institution names and tunes them, and what they finally allow a person to do."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime

from app.modules.access_control.domain.catalog import (
    ALL, DEFAULT_TITLES, DEFAULTS, FIXED_ROLES, LIMITABLE, OWN_COURSES, Permission, parse_permissions)


@dataclass(frozen=True, slots=True)
class Profile:
    """A built-in role as adjusted here, or a role the institution created."""
    institution_id: str
    key: str
    title: str
    permissions: frozenset[Permission]
    custom: bool = False
    row_version: int = 0  # 0: never changed, still the starting point
    updated_by: str | None = None
    updated_at: datetime | None = None

    @staticmethod
    def starting(institution_id, role):
        if role not in DEFAULTS:
            raise ValueError('access_profile_not_found')
        return Profile(institution_id, role, DEFAULT_TITLES[role], DEFAULTS[role])

    @staticmethod
    def create(institution_id, key, title, codes, actor, now):
        return Profile(institution_id, key, _title(title), parse_permissions(codes), True, 1, actor, now)

    def change(self, title, codes, expected_version, actor, now):
        if self.key in FIXED_ROLES:
            raise ValueError('access_profile_fixed')
        if self.row_version != expected_version:
            raise ValueError('access_concurrent_modification')
        return replace(self, title=_title(title), permissions=parse_permissions(codes),
                       row_version=self.row_version + 1, updated_by=actor, updated_at=now)

    def retitled(self, title, actor, now):
        return self.change(title, self.permissions, self.row_version, actor, now)


def _title(value):
    title = ' '.join((value or '').split())
    if not 2 <= len(title) <= 80:
        raise ValueError('access_title_invalid')
    return title


@dataclass(frozen=True, slots=True)
class Assignment:
    """An extra function on top of a member's role, for everything or for one unit."""
    id: str
    institution_id: str
    account_id: str
    profile_key: str
    unit_id: str | None
    assigned_by: str
    assigned_at: datetime

    @staticmethod
    def give(id, institution_id, member, profile, unit, unit_id, actor, now):
        if not member or member.role in FIXED_ROLES:
            raise ValueError('access_active_staff_required')
        if not profile.custom:
            raise ValueError('access_custom_profile_required')
        if unit_id:
            if not unit or not unit.active:
                raise ValueError('access_unit_not_found')
            if not profile.permissions <= LIMITABLE:
                raise ValueError('access_profile_not_limitable')
        return Assignment(id, institution_id, member.account_id, profile.key, unit_id, actor, now)


@dataclass(frozen=True, slots=True)
class Grant:
    permissions: frozenset[Permission]
    units: frozenset[str] | None = None  # None: the whole institution
    own_courses: bool = False  # only in the courses the person teaches


@dataclass(frozen=True, slots=True)
class Rights:
    grants: tuple[Grant, ...] = ()

    def allows(self, permission) -> bool:
        """For the whole institution."""
        return any(g.units is None and not g.own_courses and permission in g.permissions for g in self.grants)

    def allows_for(self, permission, unit_id) -> bool:
        return any(permission in g.permissions and not g.own_courses and (g.units is None or unit_id in g.units)
                   for g in self.grants)

    def allows_in_own_courses(self, permission) -> bool:
        return any(permission in g.permissions and g.own_courses for g in self.grants)

    def allows_somewhere(self, permission) -> bool:
        return any(permission in g.permissions for g in self.grants)

    def units_for(self, permission) -> frozenset[str] | None:
        """None means no limit; an empty set means nowhere."""
        if self.allows(permission):
            return None
        return frozenset().union(*(g.units for g in self.grants
                                   if permission in g.permissions and g.units is not None))

    def permissions_for(self, unit_id) -> frozenset[Permission]:
        return frozenset(p for p in ALL if self.allows_for(p, unit_id))

    def everywhere(self) -> frozenset[Permission]:
        return frozenset(p for p in ALL if self.allows(p))

    def somewhere(self) -> frozenset[Permission]:
        return frozenset(p for p in ALL if self.allows_somewhere(p))


def is_staff(role):
    return role != 'student'


def role_grants(role, permissions, units):
    """`units` is the member's own unit, with everything below it.

    A faculty administrator never acts outside it, and a teacher reads no further. For the
    others the unit is only where they work.
    """
    if role == 'faculty_admin' and units is None:
        units = frozenset()  # a scope is missing: nothing rather than everything
    elif role not in {'faculty_admin', 'teacher'}:
        units = None
    if role == 'owner':
        return (Grant(ALL),)
    if not is_staff(role):
        return ()
    if role == 'teacher':
        # A teacher marks, plans and publishes in their own courses, never in a colleague's.
        teaching = Grant(permissions & OWN_COURSES, own_courses=True)
        return (teaching, *_within(permissions - OWN_COURSES, units))
    return _within(permissions, units)


def _within(permissions, units):
    if units is None:
        return (Grant(permissions),)
    return (Grant(permissions - LIMITABLE), Grant(permissions & LIMITABLE, units))


def function_grant(profile, units):
    return Grant(profile.permissions if units is None else profile.permissions & LIMITABLE, units)


def ensure_within_reach(rights, *permission_sets):
    """Nobody gives, changes or removes a power they do not hold themselves."""
    if not frozenset().union(*permission_sets) <= rights.everywhere():
        raise PermissionError('access_beyond_own_rights')


def ensure_allowed(rights, permission):
    if not rights.allows(permission):
        raise PermissionError('access_forbidden')


def ensure_not_already_given(assignment, existing):
    if any(a.profile_key == assignment.profile_key and a.unit_id == assignment.unit_id for a in existing):
        raise ValueError('access_function_already_given')
