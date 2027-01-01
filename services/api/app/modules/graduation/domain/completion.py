"""Is the whole programme completed? Every year counts, not only the last one.

A course passed once stays earned, whatever the year. What a jury passed is settled: it compensated,
or accepted, what was missing. What is left must be passed before the degree.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.modules.graduation.domain.model import HonourBasis
from app.shared.domain.labels import label_key

PASSED, OWES, REPEATS = 'pass', 'carry', 'repeat'
ENDED_WELL = frozenset({PASSED, OWES})
REGISTERED = frozenset({'enrolled', 'completed'})


@dataclass(frozen=True, slots=True)
class CourseFact:
    key: str
    title: str
    credits: float
    earned: bool


@dataclass(frozen=True, slots=True)
class YearFacts:
    """One registration of the student, as its juries left it."""
    verdict: str
    courses: tuple[CourseFact, ...]
    average: float | None = None
    weight: float = 0
    honour: str | None = None
    scale: str | None = None
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Completion:
    student_id: str
    matricule: str
    name: str
    version: int
    earned: float
    recognised: float
    missing: tuple[str, ...]
    average: float | None
    honour: str | None
    problem: str | None
    evidence: tuple[str, ...]
    cycle: int = 1

    @property
    def credits(self):
        return round(self.earned + self.recognised, 2)

    @property
    def is_ready(self):
        return self.problem is None


def course_key(code, title):
    return label_key(code or title)


def earned_credits(years):
    """Two versions of a course are one course."""
    best = {}
    for year in years:
        for course in year.courses:
            if course.earned:
                best[course.key] = max(best.get(course.key, 0), course.credits)
    return round(sum(best.values()), 2)


def still_missing(years):
    settled = {c.key for y in years for c in y.courses if c.earned or y.verdict == PASSED}
    return tuple(sorted({c.key: c.title for y in years for c in y.courses if c.key not in settled}.values()))


def problem_of(years, credits, missing, required):
    last = years[-1].verdict
    if last == REPEATS:
        return 'year_to_repeat'
    if last not in ENDED_WELL:
        return 'decision_missing'
    if missing:
        return 'courses_missing'
    return 'credits_missing' if credits < required else None


def final_honour(years, basis, honour_on):
    """(average, honour): those of the last year, or of every year weighted by its credits."""
    last = years[-1]
    if basis == HonourBasis.FINAL_YEAR:
        return last.average, last.honour
    marked = [y for y in years if y.average is not None and y.weight and y.verdict != REPEATS]
    weight = sum(y.weight for y in marked)
    if not weight:
        return None, None
    average = round(sum(y.average * y.weight for y in marked) / weight, 2)
    return average, honour_on(last.scale, average)


def completion_of(student, years, recognised, terms, honour_on):
    missing, earned = still_missing(years), earned_credits(years)
    average, honour = final_honour(years, terms.honour_basis, honour_on)
    return Completion(
        student.id, student.matricule, f'{student.family_name} {student.given_names}'.strip(), student.row_version,
        earned, recognised, missing, average, honour,
        problem_of(years, earned + recognised, missing, terms.required_credits),
        tuple(e for y in years for e in y.evidence), student.cycle)


def finishes_here(student, registration):
    """Whoever is still in the promotion, whether the office already closed the year or not."""
    return student.is_active and registration is not None and registration.state in REGISTERED


def is_followed(course):
    """A course the student withdrew from is not part of the programme to complete."""
    return course.state != 'withdrawn'


def of_present_cycle(student, registrations):
    """A bachelor's years are not years of the master's."""
    return [r for r in registrations if r.cycle == student.cycle]
