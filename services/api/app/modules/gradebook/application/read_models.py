"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GradebookView:
    id: Any
    institution_id: Any
    offering_id: Any
    title: Any
    state: Any
    pass_percent: Any
    row_version: Any
    created_by: Any
    created_at: Any
    updated_at: Any


@dataclass(frozen=True)
class GradeComponentView:
    id: Any
    institution_id: Any
    gradebook_id: Any
    title: Any
    kind: Any
    weight_percent: Any
    max_score: Any
    source_assignment_id: Any
    position: Any
    created_at: Any


@dataclass(frozen=True)
class GradeMarkView:
    id: Any
    institution_id: Any
    gradebook_id: Any
    component_id: Any
    student_account_id: Any
    score: Any
    state: Any
    source_ref: Any
    validated_by: Any
    row_version: Any
    created_at: Any
    updated_at: Any
    attendance: Any
    note: Any


@dataclass(frozen=True)
class ExamAheadView:
    id: Any
    offering_id: Any
    title: Any
    starts_at: Any
    ends_at: Any
    room: Any
