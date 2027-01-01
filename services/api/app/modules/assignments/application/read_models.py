"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AssignmentView:
    id: Any
    institution_id: Any
    offering_id: Any
    title: Any
    instructions: Any
    kind: Any
    opens_at: Any
    due_at: Any
    closes_at: Any
    max_attempts: Any
    max_score: Any
    state: Any
    row_version: Any
    created_by: Any
    created_at: Any
    updated_at: Any


@dataclass(frozen=True)
class SubmissionView:
    id: Any
    institution_id: Any
    assignment_id: Any
    student_account_id: Any
    group_key: Any
    attempt_no: Any
    text_content: Any
    attachment_refs: Any
    state: Any
    submitted_at: Any
    row_version: Any
    created_at: Any
    updated_at: Any


@dataclass(frozen=True)
class CopiesToGradeView:
    assignment_id: Any
    offering_id: Any
    title: Any
    copies: Any
    oldest_at: Any


@dataclass(frozen=True)
class WorkToHandInView:
    assignment_id: Any
    offering_id: Any
    title: Any
    due_at: Any
