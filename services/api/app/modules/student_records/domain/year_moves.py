"""The passage from one academic year to the next: the jury decides, the office applies.

Passing or owing a few credits leads to the next promotion; failing leads to the same level,
where everything already earned stays earned.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum

from app.modules.student_records.domain.model import CourseRegistrationState, RegistrationState
from app.shared.domain.labels import label_key


class Move(StrEnum):
    ADVANCE = 'advance'
    ADVANCE_WITH_DEBTS = 'advance_with_debts'
    REPEAT = 'repeat'


MOVES = {'pass': Move.ADVANCE, 'carry': Move.ADVANCE_WITH_DEBTS, 'repeat': Move.REPEAT}


@dataclass(frozen=True, slots=True)
class Destination:
    id: str
    name: str
    level: str
    program_unit_id: str
    academic_year_id: str
    starts_on: object
    curriculum_id: str | None


@dataclass(frozen=True, slots=True)
class MoveLine:
    student_id: str
    matricule: str
    name: str
    move: Move | None
    sessions: tuple[str, ...] = ()
    destination: Destination | None = None
    problem: str | None = None
    version: int = 0

    def stopped(self, problem):
        return replace(self, problem=problem)

    @property
    def is_ready(self):
        return self.move is not None and self.destination is not None and not self.problem


def move_of(verdict):
    """None while some semester has no official decision."""
    return MOVES.get(verdict)


def ensure_destination(origin, destination, *, repeat):
    """Same programme, a later year, a published programme of courses, and the level that fits."""
    if destination is None:
        return
    if destination.program_unit_id != origin.program_unit_id:
        raise ValueError('year_move_other_programme')
    if destination.starts_on <= origin.starts_on:
        raise ValueError('year_move_not_later')
    if not destination.curriculum_id:
        raise ValueError('year_move_without_programme')
    if (label_key(destination.level) == label_key(origin.level)) != repeat:
        raise ValueError('year_move_level_differs')


def ensure_some_destination(*destinations):
    if not any(destinations):
        raise ValueError('year_move_destination_required')


def line_for(student, standing, upper, same):
    """Where the decision leads this student, or what is missing to say it."""
    move = move_of(standing.verdict)
    line = MoveLine(student.id, student.matricule, f'{student.family_name} {student.given_names}'.strip(), move,
                    standing.sessions, version=student.row_version)
    if move is None:
        return line.stopped('decision_missing')
    destination = same if move == Move.REPEAT else upper
    return replace(line, destination=destination) if destination else line.stopped('destination_missing')


def outcome(lines):
    """What the person who checks is shown: the basis of their agreement."""
    return '\n'.join(f'{x.student_id}|{x.version}|{x.move}|{x.destination.id if x.destination else ""}|{x.problem}'
                     for x in lines)


def ensure_agreed(checked, agreed):
    if checked != agreed:
        raise ValueError('year_move_changed')


def lines_to_apply(lines):
    ready = [x for x in lines if x.is_ready]
    if not ready:
        raise ValueError('year_move_nobody')
    return ready


def still_enrolled(registration):
    return registration is not None and registration.state == RegistrationState.ENROLLED


def closes(registration):
    """A year already closed by hand stays as it is."""
    return registration.state == RegistrationState.ENROLLED


def ensure_follows_decision(verdict, same_level, reason):
    """One student at a time, the office may depart from the jury: it writes why."""
    move = move_of(verdict)
    follows = move is not None and (move == Move.REPEAT) == same_level
    if not follows and len((reason or '').strip()) < 3:
        raise ValueError('student_progression_reason_required')


def same_level(one, other):
    return label_key(one or '') == label_key(other or '')


def earned_codes(courses, earned_ids):
    """Across two versions of a programme, a course keeps its code."""
    return frozenset(label_key(c.course_code) for c in courses if c.id in earned_ids and c.course_code)


def state_in_new_year(course, earned):
    return (CourseRegistrationState.EXEMPTED if course.code and label_key(course.code) in earned
            else CourseRegistrationState.ENROLLED)
