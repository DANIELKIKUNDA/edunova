"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class StudentRequestView:
    id: Any
    kind: Any
    subject: Any
    state: Any
    created_at: Any
    updated_at: Any


@dataclass(frozen=True)
class OpenRequestView:
    id: Any
    student_id: Any
    kind: Any
    subject: Any
    details: Any
    state: Any
    decision_reason: Any
    version: Any
    created_at: Any
