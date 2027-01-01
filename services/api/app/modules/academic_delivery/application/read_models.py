"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class PublishedResultView:
    id: Any
    institution_id: Any
    student_id: Any
    student_account_id: Any
    course_registration_id: Any
    curriculum_course_id: Any
    offering_id: Any
    gradebook_id: Any
    percent: Any
    passed: Any
    evidence_hash: Any
    published_by: Any
    published_at: Any
    attempt: Any
    obtained_percent: Any


@dataclass(frozen=True)
class OfferingCurriculumLinkView:
    id: Any
    institution_id: Any
    offering_id: Any
    curriculum_id: Any
    curriculum_course_id: Any
    cohort_id: Any
    bound_by: Any
    bound_at: Any
