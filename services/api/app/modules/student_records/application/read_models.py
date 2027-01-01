"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class StudentFileView:
    id: Any
    account_id: Any
    matricule: Any
    cohort_id: Any
    program_unit_id: Any
    given_names: Any
    family_name: Any
    email: Any
    phone_number: Any
    state: Any


@dataclass(frozen=True)
class RegistrationView:
    id: Any
    academic_year_id: Any
    cohort_id: Any
    state: Any
    registered_at: Any
    cycle: Any


@dataclass(frozen=True)
class CourseLineView:
    id: Any
    curriculum_course_id: Any
    registration_id: Any
    code: Any
    title: Any
    semester: Any
    credits: float | None
    state: Any


@dataclass(frozen=True)
class StudentEventView:
    event_type: Any
    from_state: Any
    to_state: Any
    created_at: Any
