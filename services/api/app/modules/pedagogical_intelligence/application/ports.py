"""What this context needs from Campus."""
from __future__ import annotations

from typing import Protocol

from app.modules.campus.application.contracts import ActiveMember


class CampusAccess(Protocol):
    def active_member(self, institution_id: str, account_id: str) -> ActiveMember | None: ...
    def cohort(self, institution_id: str, cohort_id: str): ...
    def cohort_student_ids(self, cohort_id: str, *, institution_id: str | None = None) -> tuple[str, ...]: ...
