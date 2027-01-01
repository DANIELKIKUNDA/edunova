"""One person, one file, one number; each programme of study is a cycle of that file.

What was earned in a cycle stays with it: a bachelor's credits never count towards the master's.
"""
from __future__ import annotations

from app.modules.student_records.domain.model import StudentState

FORMER = frozenset({StudentState.GRADUATED, StudentState.WITHDRAWN, StudentState.ARCHIVED})


def is_former(student):
    return student.state in FORMER


def ensure_may_return(student):
    """Somebody still studying here has nothing to start again."""
    if not is_former(student):
        raise ValueError('student_record_already_exists')


def ensure_graduate(student, institution_id):
    """Without an admission file, only our own graduates go on."""
    if not student or student.institution_id != institution_id or student.state != StudentState.GRADUATED:
        raise ValueError('student_graduate_required')


def ensure_year_is_new(registration):
    if registration:
        raise ValueError('student_year_already_registered')


def ensure_entrance(destination_id, known):
    if destination_id not in known:
        raise ValueError('student_entrance_not_found')
    return known[destination_id]


def ensure_chosen(student_ids):
    if not student_ids:
        raise ValueError('student_graduate_required')


def still_to_come(ends_on, today):
    return ends_on is None or ends_on >= today
