"""Institutional offer. A quote is not proof of payment."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CampusOffer:
    code: str
    label: str
    price_cdf: int
    seats: int
    duration_days: int
    grace_days: int
    active: bool
    revision: int

    def __post_init__(self):
        if (
            not self.code
            or len(self.code) > 64
            or not all(ch.isascii() and (ch.isalnum() or ch in "-_") for ch in self.code)
            or not self.label.strip()
            or len(self.label) > 160
            or self.price_cdf < 0
            or not 1 <= self.seats <= 100000
            or not 1 <= self.duration_days <= 3660
            or not 0 <= self.grace_days <= 90
            or self.revision < 1
        ):
            raise ValueError("invalid_campus_offer")

    @staticmethod
    def ensure_expected_revision(expected_revision: int) -> None:
        if expected_revision < 0:
            raise ValueError("invalid_expected_revision")

    def ensure_succeeds(self, expected_revision: int) -> None:
        """A new version of an offer takes the revision right after the one it replaces."""
        if self.revision != expected_revision + 1:
            raise ValueError("campus_offer_revision_conflict")

    @property
    def purchasable(self) -> bool:
        return self.active and self.price_cdf > 0
