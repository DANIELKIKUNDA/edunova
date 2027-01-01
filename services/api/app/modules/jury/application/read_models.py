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
