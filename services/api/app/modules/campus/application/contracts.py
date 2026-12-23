"""Published language of the Campus context.

Other contexts depend on these types only, never on Campus entities.
"""
from __future__ import annotations

from dataclasses import dataclass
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


class MemberStatus(StrEnum):
    INVITED = "invited"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    REVOKED = "revoked"


@dataclass(frozen=True, slots=True)
class ActiveMember:
    account_id: str
    role: MemberRole
    unit_id: str | None = None


@dataclass(frozen=True, slots=True)
class CohortRef:
    id: str
    program_unit_id: str
