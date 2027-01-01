"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class OwnDrawerView:
    currency: Any
    opened_at: Any
    receipts: Any
    received_minor: Any


@dataclass(frozen=True)
class DrawerView:
    id: Any
    cashier_id: Any
    currency: Any
    opened_at: Any
    closed_at: Any
    variance_minor: Any
    close_note: Any


@dataclass(frozen=True)
class OverdueView:
    student_id: Any
    currency: Any
    oldest_on: Any
    by_age: Any  # up to 30 days, 60, 90, and more
