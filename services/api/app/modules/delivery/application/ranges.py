"""Byte ranges and delivery errors."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.modules.delivery.application.ports import DeliveryStoragePort
from app.modules.delivery.domain.model import ByteSlice, DeliveryGrant
from app.modules.library.application.contracts import LibraryResource



class DeliveryError(ValueError):
    pass


class RangeNotSatisfiable(DeliveryError):
    def __init__(self, total: int) -> None:
        super().__init__("delivery_range_not_satisfiable")
        self.total = total


def parse_single_range(header: str | None, total: int) -> ByteSlice:
    if total <= 0:
        raise DeliveryError("delivery_empty_object")
    if not header:
        return ByteSlice(start=0, end=total - 1, total=total)
    raw = header.strip().lower()
    if not raw.startswith("bytes=") or "," in raw:
        raise DeliveryError("delivery_invalid_range")
    spec = raw[6:].strip()
    if "-" not in spec:
        raise DeliveryError("delivery_invalid_range")
    left, right = spec.split("-", 1)
    try:
        if left == "":
            suffix = int(right)
            if suffix <= 0:
                raise DeliveryError("delivery_invalid_range")
            start = max(0, total - suffix)
            end = total - 1
        else:
            start = int(left)
            end = total - 1 if right == "" else int(right)
    except (TypeError, ValueError) as exc:
        raise DeliveryError("delivery_invalid_range") from exc
    if start < 0 or start >= total or end < start:
        raise RangeNotSatisfiable(total)
    end = min(end, total - 1)
    return ByteSlice(start=start, end=end, total=total)
