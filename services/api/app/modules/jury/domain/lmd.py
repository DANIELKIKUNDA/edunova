"""LMD deliberation: from course marks to units, semesters, credits and an honour.

The rules belong to the institution: they are chosen for each session and kept
with it, so a past deliberation can always be explained.
"""
from dataclasses import dataclass, field
from itertools import groupby

from app.modules.jury.domain.model import JuryDecision

MARK_SCALE = 20.0
HONOUR_SCALES = {
    'none': (),
    'bien': ((16.0, 'Très bien'), (14.0, 'Bien'), (12.0, 'Assez bien'), (10.0, 'Passable')),
    'distinction': ((18.0, 'La plus grande distinction'), (16.0, 'Grande distinction'),
                    (14.0, 'Distinction'), (10.0, 'Satisfaction')),
}


@dataclass(frozen=True)
class LmdRules:
    pass_mark: float = 10.0
    compensate_in_unit: bool = True
    compensate_in_semester: bool = True
    eliminatory_mark: float | None = None  # below it, a course can never be compensated
    honours: str = 'none'
    semesters: tuple[int, ...] = ()  # those being judged; empty for the whole programme
    debt_credits: float = 0  # missing credits that do not stop a student from moving on

    def __post_init__(self):
        object.__setattr__(self, 'semesters', tuple(sorted(set(self.semesters))))
        if any(not 1 <= s <= 100 for s in self.semesters):
            raise ValueError('jury_invalid_semester')
        if not 0 < self.pass_mark <= MARK_SCALE:
            raise ValueError('jury_invalid_pass_mark')
        if self.eliminatory_mark is not None and not 0 <= self.eliminatory_mark <= self.pass_mark:
            raise ValueError('jury_invalid_eliminatory_mark')
        if not 0 <= self.debt_credits <= 60:
            raise ValueError('jury_invalid_debt')
        if self.honours not in HONOUR_SCALES:
            raise ValueError('jury_unknown_honour_scale')

    def judges(self, course):
        """A course the student withdrew from is not judged."""
        return course.state != 'withdrawn' and (not self.semesters or course.semester in self.semesters)

    def honour(self, average):
        return honour_on(self.honours, average)


def honour_on(scale, average):
    return next((label for floor, label in HONOUR_SCALES.get(scale, ()) if average >= floor), None)


@dataclass(frozen=True)
class CourseMark:
    code: str
    title: str
    semester: int
    unit: str
    credits: float
    state: str
    mark: float | None  # out of 20; None when exempted or not yet published
    eliminatory: bool = False

    @property
    def pending(self):
        return self.state == 'enrolled' or (self.mark is None and self.state != 'exempted')


@dataclass(frozen=True)
class UnitResult:
    code: str
    semester: int
    average: float | None
    credits: float
    earned: float
    outcome: str  # validated, compensated, failed or pending
    courses: tuple[CourseMark, ...] = field(default=())


@dataclass(frozen=True)
class SemesterResult:
    semester: int
    average: float | None
    credits: float
    earned: float
    units: tuple[UnitResult, ...] = field(default=())


@dataclass(frozen=True)
class Transcript:
    semesters: tuple[SemesterResult, ...]
    average: float | None
    credits: float
    earned: float
    decision: JuryDecision
    honour: str | None


def weighted_average(courses):
    """Credits are the weights; the value shown to the jury is the value compared."""
    marked = [c for c in courses if c.mark is not None]
    weight = sum(c.credits for c in marked)
    if not marked or not weight:
        return None
    return round(sum(c.mark * c.credits for c in marked) / weight, 2)


def transcript(rules, courses, min_credits):
    ordered = sorted((c for c in courses if rules.judges(c)), key=lambda c: (c.semester, c.unit, c.code))
    semesters = tuple(_semester(rules, number, tuple(group))
                      for number, group in groupby(ordered, key=lambda c: c.semester))
    average = weighted_average(ordered)
    earned = round(sum(s.earned for s in semesters), 4)
    if any(c.pending for c in ordered):
        decision = JuryDecision.DEFERRED
    elif earned >= min_credits:
        decision = JuryDecision.PASS
    else:
        owed = min_credits - earned
        decision = JuryDecision.CARRY if owed <= rules.debt_credits else JuryDecision.RETAKE
    honour = rules.honour(average) if decision == JuryDecision.PASS and average is not None else None
    return Transcript(semesters, average, round(sum(c.credits for c in ordered), 4), earned, decision, honour)


def failed_courses(rules, transcript_):
    """What is left to pass: a course kept or compensated is never taken again."""
    return tuple(c for s in transcript_.semesters for u in s.units if u.outcome == 'failed'
                 for c in u.courses if c.mark is not None and c.mark < rules.pass_mark)


def _semester(rules, number, courses):
    average = weighted_average(courses)
    # A semester is only compensated once complete and free of eliminatory marks.
    compensated = (rules.compensate_in_semester and average is not None and average >= rules.pass_mark
                   and not any(c.pending or c.eliminatory for c in courses))
    units = tuple(_unit(rules, code, number, tuple(group), compensated)
                  for code, group in groupby(courses, key=lambda c: c.unit))
    return SemesterResult(number, average, round(sum(u.credits for u in units), 4),
                          round(sum(u.earned for u in units), 4), units)


def _unit(rules, code, semester, courses, semester_compensated):
    average = weighted_average(courses)
    total = round(sum(c.credits for c in courses), 4)
    # What a student passed is kept, even when the unit fails.
    kept = round(sum(c.credits for c in courses if c.state == 'exempted'
                     or (c.mark is not None and c.mark >= rules.pass_mark)), 4)
    if any(c.pending for c in courses):
        return UnitResult(code, semester, average, total, kept, 'pending', courses)
    if kept == total and all(c.mark is None or c.mark >= rules.pass_mark for c in courses):
        return UnitResult(code, semester, average, total, total, 'validated', courses)
    in_unit = (rules.compensate_in_unit and average is not None and average >= rules.pass_mark
               and not any(c.eliminatory for c in courses))
    if in_unit or semester_compensated:
        return UnitResult(code, semester, average, total, total, 'compensated', courses)
    return UnitResult(code, semester, average, total, kept, 'failed', courses)


def course_mark(rules, *, code, title, semester, unit, credits, state, percent):
    mark = None if percent is None or state == 'exempted' else round(percent * MARK_SCALE / 100, 2)
    eliminatory = mark is not None and rules.eliminatory_mark is not None and mark < rules.eliminatory_mark
    return CourseMark(code, title, semester, unit, float(credits or 0), state, mark, eliminatory)


def ranked(rows):
    """Best average first; students without one come last, equal averages share a rank."""
    ordered = sorted(rows, key=lambda r: (r['transcript'].average is None, -(r['transcript'].average or 0), r['name']))
    rank, previous = 0, object()
    for position, row in enumerate(ordered, start=1):
        average = row['transcript'].average
        if average != previous:
            rank, previous = position, average
        yield {**row, 'rank': rank if average is not None else None}


def grid_columns(transcripts):
    """Courses met by at least one student, by semester and unit."""
    found = {}
    for unit in (u for t in transcripts for s in t.semesters for u in s.units):
        courses = found.setdefault(unit.semester, {}).setdefault(unit.code, {})
        courses.update({c.code: (c.code, c.title, c.credits) for c in unit.courses})
    return [{'semester': number, 'units': [(code, list(courses.values())) for code, courses in sorted(units.items())]}
            for number, units in sorted(found.items())]
