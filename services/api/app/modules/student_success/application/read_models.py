"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class OpenCaseView:
    id: Any
    student_id: Any
    category: Any
    severity: Any
    description: Any
    created_at: Any
    assigned_to: Any
    created_by: Any
