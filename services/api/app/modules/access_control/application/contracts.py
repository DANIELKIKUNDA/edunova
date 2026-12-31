"""Published language: what the other contexts ask before they read or write."""
from __future__ import annotations

from app.modules.access_control.domain.catalog import DEFAULTS, Permission
from app.modules.access_control.domain.model import Rights, role_grants

__all__ = ['Permission', 'Rights', 'default_rights']


def default_rights(role: str) -> Rights:
    """What a role allows before an institution changes anything."""
    return Rights(role_grants(role, DEFAULTS.get(role, frozenset()), None))
