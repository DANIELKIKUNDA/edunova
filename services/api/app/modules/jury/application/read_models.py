"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class JuryInProgressView:
    id: Any
    cohort_id: Any
    name: Any
    step: Any
    files: Any
    files_to_vote: Any
    my_votes_awaited: Any
    files_waiting: Any = 0


@dataclass(frozen=True)
class RetakeCourse:
    student_id: Any
    student_account_id: Any
    course_registration_id: Any
    curriculum_course_id: Any
    offering_id: Any
    title: Any
    mark: Any  # out of 20, the one that was judged


@dataclass(frozen=True)
class RetakeSession:
    jury_session_id: Any
    cohort_id: Any
    academic_year_id: Any
    semesters: Any
    sitting: Any
    pass_mark: Any
    courses: tuple[RetakeCourse, ...]


@dataclass(frozen=True)
class OwedCourses:
    session: Any
    decision: Any
    courses: tuple[tuple[str, float, float], ...]  # title, credits, mark


@dataclass(frozen=True)
class YearStanding:
    verdict: Any  # YearVerdict
    sessions: tuple[str, ...]  # the juries that decided
    earned: frozenset  # course registrations acquired for good
    average: Any = None  # out of 20, as the juries saw it
    weight: Any = 0  # the credits behind that average
    honour: Any = None
    scale: Any = None  # the scale of honours these juries used
    evidence: tuple[str, ...] = ()
