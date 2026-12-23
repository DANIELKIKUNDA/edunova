"""Campus paid order: terms frozen at checkout time."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass
class CampusPaidOrder:
    id: str
    institution_id: str
    account_id: str
    offer_code: str
    offer_revision: int
    amount_cdf: int
    seats: int
    duration_days: int
    grace_days: int
    idempotency_key: str
    payment_id: str
    license_id: str | None
    status: str
    created_at: datetime

    def license_period(self, *, now: datetime, previous_ends_at: datetime | None):
        """A renewal starts when the current term ends, never earlier than now."""
        start = now
        if previous_ends_at is not None:
            if previous_ends_at.tzinfo is None:
                previous_ends_at = previous_ends_at.replace(tzinfo=timezone.utc)
            start = max(now, previous_ends_at)
        end = start + timedelta(days=self.duration_days)
        return start, end, end + timedelta(days=self.grace_days)
