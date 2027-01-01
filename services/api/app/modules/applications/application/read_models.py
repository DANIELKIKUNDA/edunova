"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SubmittedApplicationView:
    id: Any
    campaign_id: Any
    submitted_at: Any
