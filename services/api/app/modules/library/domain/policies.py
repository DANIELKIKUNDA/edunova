"""The catalog cursor is an opaque, bounded offset."""
from __future__ import annotations

import base64

MAX_CATALOG_OFFSET = 10_000_000


def encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(str(max(0, offset)).encode()).decode().rstrip("=")


def decode_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        value = int(base64.urlsafe_b64decode(padded.encode()).decode())
    except Exception as exc:
        raise ValueError("invalid_library_cursor") from exc
    if value < 0 or value > MAX_CATALOG_OFFSET:
        raise ValueError("invalid_library_cursor")
    return value
