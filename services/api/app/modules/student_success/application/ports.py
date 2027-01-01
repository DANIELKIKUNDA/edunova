"""What this context needs from Campus."""
from __future__ import annotations

from typing import Protocol

from app.modules.campus.application.contracts import ActiveMember


class CampusAccess(Protocol):
    def active_member(self, institution_id: str, account_id: str) -> ActiveMember | None: ...


class Courses(Protocol):
    def taught_by(self, institution_id: str, account_id: str) -> tuple: ...
