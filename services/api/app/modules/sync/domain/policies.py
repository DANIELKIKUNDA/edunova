"""Rules about devices, a whole push batch, a client cursor and change retention."""
from __future__ import annotations

from datetime import datetime, timedelta


MAX_PUSH_BATCH = 100
MAX_PULL_PAGE = 500


def bounded_page_limit(requested: int, maximum: int = MAX_PULL_PAGE) -> int:
    return max(1, min(requested, maximum))


def ensure_valid_cursor(cursor: int) -> None:
    if cursor < 0:
        raise ValueError("invalid_sync_cursor")


def ensure_batch_size(count: int, maximum: int) -> None:
    if count > maximum:
        raise ValueError("sync_batch_too_large")


def ensure_unique_in_batch(mutation_id: str, seen: set[str]) -> None:
    """Remembers the id; a batch cannot carry the same mutation twice."""
    if mutation_id in seen:
        raise ValueError("duplicate_mutation_id_in_batch")
    seen.add(mutation_id)


def ensure_device_id_free(device, account_id: str) -> None:
    """A device id already held by another account cannot be registered again."""
    if device and device.account_id != account_id:
        raise ValueError("device_id_already_registered")


def ensure_device_owned(device, account_id: str) -> None:
    if device is None or device.account_id != account_id:
        raise ValueError("sync_device_not_registered")


def ensure_device_not_revoked(device) -> None:
    if device.revoked_at is not None:
        raise ValueError("sync_device_revoked")


def ensure_device_usable(device, account_id: str) -> None:
    """Only the owner's device, and only while it is not revoked, may sync."""
    ensure_device_owned(device, account_id)
    ensure_device_not_revoked(device)


def acknowledged_cursor(current: int, cursor: int, latest: int) -> int:
    """A device cannot acknowledge changes that do not exist, nor move backwards."""
    if cursor > latest:
        raise ValueError("sync_ack_cursor_ahead")
    return max(current, cursor)


def revocation_time(previous: datetime | None, now: datetime) -> datetime:
    """Revoking again keeps the first revocation date."""
    return previous or now


def active_device_since(now: datetime, inactive_days: int) -> datetime:
    """Devices silent for longer (at least a week) no longer hold back compaction."""
    return now - timedelta(days=max(7, inactive_days))


def compaction_floor(current_floor: int, acked_cursors: list[int], latest: int, safety_window: int) -> int:
    """Keep a safety window behind the slowest active device; the floor never goes back."""
    slowest = min(acked_cursors) if acked_cursors else latest
    return max(current_floor, max(0, slowest - max(0, safety_window)))


def replay_retention_cutoff(now: datetime) -> datetime:
    """Applied mutation ids are kept 90 days for replay protection."""
    return now - timedelta(days=90)
