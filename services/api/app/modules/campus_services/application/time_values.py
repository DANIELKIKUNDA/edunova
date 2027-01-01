"""Time helpers."""
from __future__ import annotations
from datetime import UTC, timedelta



def utc(value):
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
