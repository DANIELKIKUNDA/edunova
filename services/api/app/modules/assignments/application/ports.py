"""What this context needs from Campus."""
from __future__ import annotations

from typing import Protocol

from app.modules.campus.application.contracts import ActiveMember


class CampusAccess(Protocol):
    def active_member(self, institution_id: str, account_id: str) -> ActiveMember | None: ...
    def enrolled_cohort_ids(self, institution_id: str, student_id: str) -> frozenset[str]: ...
    def cohort_student_ids(self, cohort_id: str) -> tuple[str, ...]: ...
