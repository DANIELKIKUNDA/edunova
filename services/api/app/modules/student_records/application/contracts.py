"""Published language of the Student records context."""
from __future__ import annotations

from enum import StrEnum


class StudentStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    WITHDRAWN = "withdrawn"
    GRADUATED = "graduated"
    ARCHIVED = "archived"


class RegistrationStatus(StrEnum):
    ENROLLED = "enrolled"
    SUSPENDED = "suspended"
    WITHDRAWN = "withdrawn"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class CourseStatus(StrEnum):
    ENROLLED = "enrolled"
    VALIDATED = "validated"
    FAILED = "failed"
    EXEMPTED = "exempted"
    WITHDRAWN = "withdrawn"
