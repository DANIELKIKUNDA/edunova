"""What this context needs from Campus."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from app.modules.campus.application.contracts import ActiveMember, InstitutionProfile
from app.modules.graduation.application.contracts import ConferredDegree


class CampusAccess(Protocol):
    def active_member(self, institution_id: str, account_id: str) -> ActiveMember | None: ...
    def institution_profile(self, institution_id: str) -> InstitutionProfile | None: ...


class Degrees(Protocol):
    """The register: a degree that stands, or nothing."""
    def standing(self, institution_id: str, student_id: str) -> ConferredDegree | None: ...
    def many(self, institution_id: str, award_ids) -> tuple[ConferredDegree, ...]: ...


@dataclass(frozen=True, slots=True)
class DiplomaText:
    institution: str
    holder: str
    birth_date: str | None
    matricule: str
    title: str
    honour: str | None
    conferred_on: date
    register_number: str
    serial_number: str
    verification: str


class RenderDiploma(Protocol):
    def __call__(self, text: DiplomaText) -> bytes: ...


class BindPages(Protocol):
    def __call__(self, pdfs: tuple[bytes, ...]) -> bytes: ...
