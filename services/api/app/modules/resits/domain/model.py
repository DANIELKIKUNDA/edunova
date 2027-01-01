"""Resits: students sit again only for what a jury did not accept.

Marks are out of 20. The first mark stays in the file; the institution chooses, for each
session, which mark is retained.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

SCALE = 20


class KeptMark(StrEnum):
    BEST = 'best'      # the better of the two
    LAST = 'last'      # the resit replaces the first mark
    CAPPED = 'capped'  # the better of the two, never above the pass mark


@dataclass(frozen=True, slots=True)
class ResitSession:
    id: str
    institution_id: str
    jury_session_id: str
    cohort_id: str
    academic_year_id: str
    semesters: tuple[int, ...]
    name: str
    sitting: int
    pass_mark: float
    kept_mark: KeptMark
    created_by: str
    created_at: datetime

    @staticmethod
    def open(id, institution_id, retakes, *, name, kept_mark, earlier, created_by, now):
        """`retakes` comes from a published jury; `earlier` tells whether its resits already exist."""
        if earlier:
            raise ValueError('resit_session_exists')
        if not retakes.courses:
            raise ValueError('resit_nobody')
        name = name.strip()
        if not name or len(name) > 160:
            raise ValueError('resit_name_required')
        return ResitSession(id, institution_id, retakes.jury_session_id, retakes.cohort_id, retakes.academic_year_id,
                            tuple(retakes.semesters), name, retakes.sitting + 1, retakes.pass_mark, KeptMark(kept_mark),
                            created_by, now)

    def covers(self, semesters):
        """An empty set of semesters is the whole programme."""
        return not semesters or not self.semesters or bool(set(semesters) & set(self.semesters))

    def retained(self, entry):
        """An absent student keeps the first mark."""
        if entry.absent:
            return entry.first_mark
        if self.kept_mark == KeptMark.LAST:
            return entry.obtained
        best = max(entry.first_mark, entry.obtained)
        return min(best, self.pass_mark) if self.kept_mark == KeptMark.CAPPED else best

    def is_passed(self, entry):
        return self.retained(entry) >= self.pass_mark


@dataclass(frozen=True, slots=True)
class ResitCourse:
    id: str
    session_id: str
    institution_id: str
    curriculum_course_id: str
    offering_id: str
    title: str
    starts_at: datetime | None
    room: str | None
    published_at: datetime | None
    published_by: str | None
    row_version: int

    @property
    def is_published(self):
        return self.published_at is not None

    def ensure_open(self):
        if self.is_published:
            raise ValueError('resit_course_published')

    def ensure_version(self, expected):
        if self.row_version != expected:
            raise ValueError('resit_concurrent_modification')

    def planned(self, expected, starts_at, room):
        self.ensure_version(expected)
        self.ensure_open()
        if starts_at is None or starts_at.tzinfo is None:
            raise ValueError('resit_date_required')
        return replace(self, starts_at=starts_at, room=(room or '').strip()[:160] or None, row_version=self.row_version + 1)

    def published(self, expected, entries, by, now):
        """Every student has a mark or is noted absent: nobody is forgotten."""
        self.ensure_version(expected)
        self.ensure_open()
        if any(not e.is_filled for e in entries):
            raise ValueError('resit_marks_missing')
        return replace(self, published_at=now, published_by=by, row_version=self.row_version + 1)


@dataclass(frozen=True, slots=True)
class ResitEntry:
    id: str
    course_id: str
    student_id: str
    student_account_id: str
    course_registration_id: str
    first_mark: float
    obtained: float | None
    absent: bool
    entered_by: str | None
    row_version: int
    updated_at: datetime

    @property
    def is_filled(self):
        return self.absent or self.obtained is not None

    def marked(self, expected, obtained, absent, by, now):
        if self.row_version != expected:
            raise ValueError('resit_concurrent_modification')
        if absent == (obtained is not None):
            raise ValueError('resit_mark_or_absence')
        if obtained is not None and not (math.isfinite(obtained) and 0 <= obtained <= SCALE):
            raise ValueError('resit_invalid_mark')
        return replace(self, obtained=obtained, absent=absent, entered_by=by, row_version=self.row_version + 1,
                       updated_at=now)


def as_percent(mark):
    return None if mark is None else round(mark * 100 / SCALE, 2)
