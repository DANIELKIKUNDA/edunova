"""What this context needs from Campus."""
from __future__ import annotations

from typing import Protocol

from app.modules.campus.application.contracts import PeriodRef, UnitRef


class CampusAccess(Protocol):
    def unit(self, institution_id: str, unit_id: str) -> UnitRef | None: ...
    def period(self, institution_id: str, period_id: str) -> PeriodRef | None: ...
