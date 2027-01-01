"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class OfferingView:
    id: Any
    institution_id: Any
    course_id: Any
    cohort_id: Any
    academic_period_id: Any
    label: Any
    state: Any
    row_version: Any
    created_at: Any
    updated_at: Any


@dataclass(frozen=True)
class TeachingSessionView:
    id: Any
    institution_id: Any
    offering_id: Any
    title: Any
    starts_at: Any
    ends_at: Any
    state: Any
    summary: Any
    next_topic: Any
    row_version: Any
    created_by: Any
    created_at: Any
    updated_at: Any


@dataclass(frozen=True)
class TopicView:
    id: Any
    institution_id: Any
    syllabus_id: Any
    position: Any
    title: Any
    description: Any
    learning_objectives: Any
    concept_refs: Any
    planned_minutes: Any
    state: Any
    row_version: Any
    updated_at: Any
