"""What an unpaid debt prevents. Each institution decides; nothing is blocked until it does."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum


class Process(StrEnum):
    REGISTRATION = 'registration'
    TRANSCRIPT = 'transcript'
    DIPLOMA = 'diploma'


LABELS = {Process.REGISTRATION: 'La réinscription à une nouvelle année',
          Process.TRANSCRIPT: 'La délivrance d’un relevé de cotes',
          Process.DIPLOMA: 'La délivrance d’un diplôme'}


@dataclass(frozen=True, slots=True)
class HoldRules:
    """Processes stopped while a student has an overdue payment."""
    institution_id: str
    blocked: frozenset[Process] = frozenset()
    row_version: int = 0
    updated_by: str | None = None
    updated_at: datetime | None = None

    def change(self, codes, expected_version, actor, now):
        if self.row_version != expected_version:
            raise ValueError('hold_rules_concurrent_modification')
        try:
            blocked = frozenset(Process(code) for code in codes)
        except ValueError as error:
            raise ValueError('hold_rules_unknown_process') from error
        return replace(self, blocked=blocked, row_version=self.row_version + 1, updated_by=actor, updated_at=now)

    def stopped(self, *, has_overdue_payment):
        return self.blocked if has_overdue_payment else frozenset()


def has_overdue(balances):
    """`balances` are (currency, charged, paid, overdue, next due date)."""
    return any(overdue > 0 for _, _, _, overdue, _ in balances)


def ensure_not_stopped(process, stopped):
    if process in stopped:
        raise ValueError('student_hold_overdue_payment')


def ensure_may_change(allowed):
    if not allowed:
        raise PermissionError('hold_rules_forbidden')
