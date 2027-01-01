"""Published language of the graduation context."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class ConferredDegree:
    """What an official document may state about a degree that stands."""
    id: str
    student_id: str
    title: str
    register_number: str
    conferred_on: date
    honour: str | None
    credits_earned: float
    evidence_hash: str
