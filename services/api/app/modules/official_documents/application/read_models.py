"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class IssuedDocumentView:
    id: Any
    kind: Any
    title: Any
    serial_number: Any
    state: Any
    issued_at: Any
