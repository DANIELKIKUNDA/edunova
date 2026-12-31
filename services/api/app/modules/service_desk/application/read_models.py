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
