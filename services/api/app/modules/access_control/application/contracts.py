"""Published language: what the other contexts ask before they read or write."""
from __future__ import annotations

from app.modules.access_control.domain.catalog import DEFAULTS, Permission
from app.modules.access_control.domain.model import Rights, role_grants

__all__ = ['DEFAULTS', 'Permission', 'Rights', 'default_rights', 'may', 'may_somewhere', 'only_in_own_courses', 'units_of']


def default_rights(role: str, units: frozenset[str] | None = None) -> Rights:
    """What a role allows before an institution changes anything."""
    return Rights(role_grants(role, DEFAULTS.get(role, frozenset()), units))


def _rights(member) -> Rights:
    return getattr(member, 'rights', None) or default_rights(str(member.role))


def may(member, permission: Permission, unit=None, *, teaches: bool = False) -> bool:
    """Everywhere, in this unit (a value, or a function when finding it costs a read), or in one's own course."""
    rights = _rights(member)
    if rights.allows(permission) or (teaches and rights.allows_in_own_courses(permission)):
        return True
    if unit is None or not rights.units_for(permission):
        return False
    return rights.allows_for(permission, unit() if callable(unit) else unit)


def may_somewhere(member, permission: Permission) -> bool:
    return _rights(member).allows_somewhere(permission)


def units_of(member, permission: Permission) -> frozenset[str] | None:
    """The units where the member holds it: None without limit, empty for nowhere."""
    return _rights(member).units_for(permission)


def only_in_own_courses(member, permission: Permission) -> bool:
    rights = _rights(member)
    return rights.allows_in_own_courses(permission) and not rights.allows(permission) and not rights.units_for(permission)
