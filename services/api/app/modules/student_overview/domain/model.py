"""What needs attention in a student's file, and what it prevents."""
from dataclasses import dataclass
from datetime import date

SEARCH_LIMIT = 20
EVENTS_SHOWN = 20
REQUESTS_SHOWN = 20


@dataclass(frozen=True)
class AttentionPoint:
    code: str
    blocks: tuple[str, ...] = ()  # what cannot happen until it is settled
    due_on: date | None = None
    label: str | None = None  # the words of whoever placed the hold


@dataclass(frozen=True)
class Balance:
    currency: str
    charged_minor: int
    paid_minor: int
    overdue_minor: int
    next_due_on: date | None

    @property
    def remaining_minor(self):
        return self.charged_minor - self.paid_minor


def is_overdue(balances):
    return any(b.overdue_minor > 0 for b in balances)


def is_registered(registrations, is_open_year):
    return any(r.state == 'enrolled' and is_open_year(r.academic_year_id) for r in registrations)


def marks_are_stopped(situations):
    return any('marks' in s.stops for s in situations)


def visible_situations(situations, sections):
    """A late payment is told only to those who may know about the fees."""
    return tuple(s for s in situations if s.code != 'payment_overdue' or 'finance_status' in sections)


def attention_points(*, student_state, registered_this_year, balances, requests, situations=()):
    """Most serious first. A situation only blocks what the institution decided."""
    points = []
    if student_state != 'active':
        points.append(AttentionPoint(f'student_{student_state}', ('registration',)))
    elif not registered_this_year:
        points.append(AttentionPoint('registration_missing', ('courses', 'exams')))
    if any(r.state == 'action_required' for r in requests):
        points.append(AttentionPoint('request_waiting_for_student'))
    points += [AttentionPoint(s.code, tuple(sorted(s.stops)), label=s.label) for s in situations]
    if not is_overdue(balances):
        due = [b.next_due_on for b in balances if b.remaining_minor > 0 and b.next_due_on]
        if due:
            points.append(AttentionPoint('payment_due', (), min(due)))
    return tuple(points)


def attendance_percent(statuses):
    """Share of the recorded sessions the student attended; excused absences do not count."""
    counted = [s for s in statuses if s not in {'justified'}]
    if not counted:
        return None
    return round(100 * sum(s in {'present', 'late'} for s in counted) / len(counted))


@dataclass(frozen=True)
class Progress:
    earned: float
    total: float


_BEST_STATE = {'validated': 0, 'exempted': 1, 'enrolled': 2, 'failed': 3, 'withdrawn': 4}


def of_present_cycle(registrations):
    """Progress is measured in the programme followed today, not in the ones already finished."""
    last = max((r.cycle for r in registrations), default=None)
    return tuple(r for r in registrations if r.cycle == last)


def distinct_courses(courses):
    """A new academic year copies the curriculum again: each course counts once, at its best."""
    best = {}
    for course in courses:
        known = best.get(course.curriculum_course_id)
        if known is None or _BEST_STATE[course.state] < _BEST_STATE[known.state]:
            best[course.curriculum_course_id] = course
    return tuple(best.values())


def progress(courses):
    """Credits towards the diploma, over distinct courses of the curriculum."""
    earned = sum(c.credits or 0 for c in courses if c.state in {'validated', 'exempted'})
    return Progress(round(earned, 2), round(sum(c.credits or 0 for c in courses), 2))


def search_text(value):
    """At least two characters: a search is not a way to list every student."""
    text = ' '.join((value or '').split())
    if len(text) < 2:
        raise ValueError('student_search_too_short')
    return text[:80]
