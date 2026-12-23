"""Published language of the Academic catalog context."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CurriculumRef:
    id: str
    program_unit_id: str
    academic_year_id: str | None
    published: bool
    code: str
    title: str
    version: int


@dataclass(frozen=True, slots=True)
class CourseRef:
    id: str
    semester: int
    code: str | None
    title: str
    credits: float | None
