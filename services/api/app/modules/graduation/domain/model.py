"""The degree: who earned it, on what evidence, and its line in the register."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime
from enum import StrEnum

MAX_CREDITS = 600
REASON_MIN, REASON_MAX = 3, 1000


class Grade(StrEnum):
    BACHELOR = 'bachelor'
    MASTER = 'master'
    DOCTORATE = 'doctorate'
    OTHER = 'other'


# What the three-cycle system usually asks; each institution may ask for something else.
USUAL_CREDITS = {Grade.BACHELOR: 180, Grade.MASTER: 120, Grade.DOCTORATE: 180, Grade.OTHER: 60}


class HonourBasis(StrEnum):
    FINAL_YEAR = 'final_year'
    PROGRAMME = 'programme'


class AwardState(StrEnum):
    CONFERRED = 'conferred'
    WITHDRAWN = 'withdrawn'


def written_reason(reason):
    reason = (reason or '').strip()
    if not REASON_MIN <= len(reason) <= REASON_MAX:
        raise ValueError('graduation_reason_required')
    return reason


@dataclass(frozen=True, slots=True)
class DegreeTerms:
    """What the institution grants to this promotion, and what it asks for."""
    grade: Grade
    title: str
    required_credits: float
    honour_basis: HonourBasis
    conferred_on: date

    @staticmethod
    def of(grade, title, required_credits, honour_basis, conferred_on, today):
        title = ' '.join((title or '').split())
        if not 3 <= len(title) <= 200:
            raise ValueError('graduation_title_required')
        if not 0 < required_credits <= MAX_CREDITS:
            raise ValueError('graduation_credits_invalid')
        if conferred_on > today:
            raise ValueError('graduation_date_in_future')
        return DegreeTerms(Grade(grade), title, float(required_credits), HonourBasis(honour_basis), conferred_on)


@dataclass(frozen=True, slots=True)
class PriorCredits:
    """Credits earned before the institution used EduNova, or elsewhere, recognised in writing."""
    id: str
    institution_id: str
    student_id: str
    credits: float
    reason: str
    recognised_by: str
    recognised_at: datetime
    cycle: int = 1  # of the student's file

    @staticmethod
    def recognise(id, institution_id, student_id, credits, reason, actor_id, now, cycle=1):
        """A later recognition replaces the former; zero cancels it."""
        if not 0 <= credits <= MAX_CREDITS:
            raise ValueError('graduation_credits_invalid')
        return PriorCredits(id, institution_id, student_id, float(credits), written_reason(reason), actor_id, now, cycle)


@dataclass(frozen=True, slots=True)
class Award:
    id: str
    institution_id: str
    student_id: str
    program_unit_id: str
    cohort_id: str
    academic_year_id: str
    register_year: int
    register_rank: int
    grade: Grade
    title: str
    conferred_on: date
    credits_earned: float
    credits_required: float
    average: float | None
    honour: str | None
    evidence_hash: str
    state: AwardState
    conferred_by: str
    created_at: datetime
    withdrawn_by: str | None = None
    withdrawn_at: datetime | None = None
    withdrawal_reason: str | None = None
    cycle: int = 1  # of the student's file

    @property
    def register_number(self):
        return f'{self.register_year}/{self.register_rank:04d}'

    @property
    def is_conferred(self):
        return self.state == AwardState.CONFERRED

    def withdrawn(self, actor_id, reason, now):
        """The line stays in the register, with the reason; its number is never given again."""
        if not self.is_conferred:
            raise ValueError('graduation_award_not_active')
        return replace(self, state=AwardState.WITHDRAWN, withdrawn_by=actor_id, withdrawn_at=now,
                       withdrawal_reason=written_reason(reason))
