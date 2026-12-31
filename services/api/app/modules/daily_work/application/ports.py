"""What the day of work reads from the other contexts, one port per subject."""
from __future__ import annotations

from typing import Any, Protocol

from app.modules.campus.application.contracts import ActiveMember


class CampusAccess(Protocol):
    def active_member(self, institution_id: str, account_id: str) -> ActiveMember | None: ...
    def open_year_ids(self, institution_id: str, today) -> frozenset[str]: ...
    def cohort_names(self, institution_id: str) -> dict[str, str]: ...


class Applications(Protocol):
    def submitted(self, institution_id: str) -> tuple: ...


class AdmissionFiles(Protocol):
    def stages(self, institution_id: str) -> dict[str, str]: ...


class Campaigns(Protocol):
    def programmes(self, institution_id: str) -> dict[str, str]: ...


class Requests(Protocol):
    def open_counts(self, institution_id: str) -> dict[str, int]: ...
    def open(self, institution_id: str, limit: int) -> tuple: ...


class StudentFiles(Protocol):
    def files(self, institution_id: str, student_ids) -> dict[str, Any]: ...
    def registration_counts(self, institution_id: str, year_ids, units: frozenset[str] | None) -> tuple: ...


class FollowUp(Protocol):
    def open_cases(self, institution_id: str) -> tuple: ...
