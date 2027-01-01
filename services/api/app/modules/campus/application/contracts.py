"""Published language of the Campus context.

Other contexts depend on these types only, never on Campus entities.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum


class MemberRole(StrEnum):
    OWNER = "owner"
    RECTOR = "rector"
    ADMIN = "admin"
    ACADEMIC_ADMIN = "academic_admin"
    FACULTY_ADMIN = "faculty_admin"
    TEACHER = "teacher"
    STUDENT = "student"
    AUDITOR = "auditor"
    CASHIER = "cashier"
    FINANCE_OFFICER = "finance_officer"
    REGISTRAR = "registrar"


class MemberStatus(StrEnum):
    INVITED = "invited"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    REVOKED = "revoked"


class UnitType(StrEnum):
    CAMPUS = "campus"
    SECTION = "section"
    FACULTY = "faculty"
    DEPARTMENT = "department"
    PROGRAM = "program"


class PeriodType(StrEnum):
    ACADEMIC_YEAR = "academic_year"
    SEMESTER = "semester"
    TERM = "term"


@dataclass(frozen=True, slots=True)
class ActiveMember:
    account_id: str
    role: MemberRole
    unit_id: str | None = None
    find_rights: Callable | None = field(default=None, compare=False, repr=False)

    @property
    def rights(self):
        """What this institution allows the member to do, looked up only when asked."""
        return self.find_rights() if self.find_rights else None


@dataclass(frozen=True, slots=True)
class CohortRef:
    id: str
    program_unit_id: str
    academic_period_id: str | None = None
    active: bool | None = None


@dataclass(frozen=True, slots=True)
class CohortLine:
    """A promotion as people name it."""
    id: str
    name: str
    level: str
    program_unit_id: str
    academic_period_id: str


@dataclass(frozen=True, slots=True)
class UnitRef:
    id: str
    kind: UnitType
    active: bool
    parent_id: str | None


@dataclass(frozen=True, slots=True)
class PeriodRef:
    id: str
    kind: PeriodType
    active: bool
    parent_id: str | None
    starts_on: date | None
    ends_on: date | None


@dataclass(frozen=True, slots=True)
class InstitutionProfile:
    name: str
    legal_name: str | None
    country_code: str


@dataclass(frozen=True, slots=True)
class PublicInstitution:
    id: str
    slug: str
    name: str
    city: str | None
    country_code: str
    logo_url: str | None
    active: bool


@dataclass(frozen=True, slots=True)
class NamedRef:
    id: str
    code: str | None
    name: str
