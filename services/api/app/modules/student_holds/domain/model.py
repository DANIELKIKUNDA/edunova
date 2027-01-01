"""What stops a student, and which processes it stops. Each institution writes its own policy.

Two situations are noticed automatically (a late payment, a library book not returned); staff may
also place a hold by hand. A waiver lets one student go on, for a stated reason and until a date.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime
from enum import StrEnum


class Process(StrEnum):
    REGISTRATION = 'registration'
    MARKS = 'marks'
    ATTESTATION = 'attestation'
    TRANSCRIPT = 'transcript'
    DIPLOMA = 'diploma'
    LIBRARY = 'library'


class Reason(StrEnum):
    PAYMENT_OVERDUE = 'payment_overdue'
    LIBRARY_OVERDUE = 'library_overdue'


PROCESS_LABELS = {
    Process.REGISTRATION: 'La réinscription à une nouvelle année',
    Process.MARKS: 'La consultation de ses propres résultats',
    Process.ATTESTATION: 'La délivrance d’une attestation ou d’un certificat',
    Process.TRANSCRIPT: 'La délivrance d’un relevé de cotes',
    Process.DIPLOMA: 'La délivrance d’un diplôme',
    Process.LIBRARY: 'Un nouvel emprunt à la bibliothèque',
}
REASON_LABELS = {
    Reason.PAYMENT_OVERDUE: 'Un paiement est en retard',
    Reason.LIBRARY_OVERDUE: 'Un livre de la bibliothèque n’a pas été rendu',
}


def _processes(codes):
    try:
        return frozenset(Process(code) for code in codes)
    except ValueError as error:
        raise ValueError('hold_rules_unknown_process') from error


def _reason(text):
    text = ' '.join((text or '').split())
    if not 3 <= len(text) <= 300:
        raise ValueError('student_hold_reason_required')
    return text


@dataclass(frozen=True, slots=True)
class HoldPolicy:
    """For each situation, what it stops. Empty until the institution decides."""
    institution_id: str
    blocked: frozenset[tuple[Reason, Process]] = frozenset()
    row_version: int = 0
    updated_by: str | None = None
    updated_at: datetime | None = None

    def change(self, blocked, expected_version, actor, now):
        """`blocked` maps each situation to the processes it stops."""
        if self.row_version != expected_version:
            raise ValueError('hold_rules_concurrent_modification')
        try:
            pairs = frozenset((Reason(reason), process) for reason, codes in blocked.items() for process in _processes(codes))
        except ValueError as error:
            raise ValueError('hold_rules_unknown_process') from error
        return replace(self, blocked=pairs, row_version=self.row_version + 1, updated_by=actor, updated_at=now)

    def stops(self, reason):
        return frozenset(process for r, process in self.blocked if r == reason)


@dataclass(frozen=True, slots=True)
class PlacedHold:
    """A hold set by hand: missing document, disciplinary measure, equipment not returned..."""
    id: str
    institution_id: str
    student_id: str
    reason: str
    processes: frozenset[Process]
    placed_by: str
    placed_at: datetime
    expires_on: date | None = None
    released_by: str | None = None
    released_at: datetime | None = None
    release_note: str | None = None

    @staticmethod
    def place(id, institution_id, student_id, reason, codes, expires_on, actor, now):
        processes = _processes(codes)
        if not processes:
            raise ValueError('student_hold_process_required')
        if expires_on and expires_on < now.date():
            raise ValueError('student_hold_date_past')
        return PlacedHold(id, institution_id, student_id, _reason(reason), processes, actor, now, expires_on)

    def is_active(self, today):
        return self.released_at is None and (self.expires_on is None or self.expires_on >= today)

    def release(self, note, actor, now):
        """Never deleted: the history of a hold stays readable."""
        if not self.is_active(now.date()):
            raise ValueError('student_hold_not_active')
        return replace(self, released_by=actor, released_at=now, release_note=_reason(note))


@dataclass(frozen=True, slots=True)
class Waiver:
    """One student goes on despite a hold, for these processes and until this date."""
    id: str
    institution_id: str
    student_id: str
    processes: frozenset[Process]
    reason: str
    until: date
    granted_by: str
    granted_at: datetime

    @staticmethod
    def grant(id, institution_id, student_id, codes, reason, until, actor, now):
        processes = _processes(codes)
        if not processes:
            raise ValueError('student_hold_process_required')
        if until < now.date():
            raise ValueError('student_hold_date_past')
        return Waiver(id, institution_id, student_id, processes, _reason(reason), until, actor, now)

    def is_active(self, today):
        return self.until >= today


@dataclass(frozen=True, slots=True)
class Situation:
    """One thing that weighs on the student now, with what it really stops."""
    code: str
    label: str
    stops: frozenset[Process]
    waived: frozenset[Process] = frozenset()


def situations(policy, reasons, placed, waivers, today):
    """What the policy and the holds stop, minus what a waiver currently allows."""
    waived = frozenset().union(*(w.processes for w in waivers if w.is_active(today)))
    found = [(reason, REASON_LABELS[reason], policy.stops(reason)) for reason in reasons]
    found += [('placed', hold.reason, hold.processes) for hold in placed if hold.is_active(today)]
    return tuple(Situation(code, label, stops - waived, stops & waived) for code, label, stops in found)


def reasons_of(balances, late_loans):
    """`balances` are (currency, charged, paid, overdue, next due date)."""
    if any(overdue > 0 for _, _, _, overdue, _ in balances):
        yield Reason.PAYMENT_OVERDUE
    if late_loans:
        yield Reason.LIBRARY_OVERDUE


def ensure_not_stopped(process, found):
    for situation in found:
        if process in situation.stops:
            raise ValueError(f'student_hold_{situation.code}')


def ensure_may(allowed):
    if not allowed:
        raise PermissionError('student_hold_forbidden')


def ensure_found(value):
    if not value:
        raise ValueError('student_hold_not_found')
    return value
