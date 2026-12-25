"""What this context needs from Campus."""
from __future__ import annotations

from typing import Protocol

from app.modules.campus.application.contracts import ActiveMember, CohortRef, PeriodRef


class CampusAccess(Protocol):
    def active_member(self, institution_id: str, account_id: str) -> ActiveMember | None: ...
    def cohort(self, institution_id: str, cohort_id: str) -> CohortRef | None: ...
    def period(self, institution_id: str, period_id: str) -> PeriodRef | None: ...
