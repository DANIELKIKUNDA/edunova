"""The work waiting for a member today, in the order it should be done."""
from __future__ import annotations

from collections import Counter
from datetime import date

REQUESTS_ON_FIRST_SCREEN = 5
REQUESTS_IN_QUEUE = 100
STUDENTS_ON_FIRST_SCREEN = 5
LESSONS_ON_FIRST_SCREEN = 5
DAYS_AHEAD = 7
EXAM_DAYS_AHEAD = 30
RESULT_DAYS_SHOWN = 14
GAP_DAYS_SHOWN = 7
COURSES_ON_FIRST_SCREEN = 5
MONEY_DAYS_COMPARED = 30
REPORT_DAYS_ALLOWED = 7
# Marks are often published after the semester itself is over.
MARKS_DAYS_AFTER_PERIOD = 120
_MOST_SERIOUS_FIRST = {'high': 0, 'medium': 1, 'low': 2}


def ensure_member(member):
    if not member:
        raise PermissionError('campus_membership_required')


def ensure_may_open_queue(allowed):
    if not allowed:
        raise PermissionError('daily_work_forbidden')


def is_learner(role):
    return role == 'student'


def within(units, unit):
    """`units` is None when the function is not limited to a part of the institution."""
    return units is None or unit in units


def somewhere(units):
    return units is None or bool(units)


def applications_waiting(applications, stages, programmes, units, today: date):
    """`stages` says, per application, what the admission file still needs."""
    waiting = [(stages.get(a.id, 'to_check'), a.submitted_at.date()) for a in applications
               if within(units, programmes.get(a.campaign_id))]
    to_check = [day for stage, day in waiting if stage == 'to_check']
    return {'to_check': len(to_check),
            'to_decide': sum(stage == 'to_decide' for stage, _ in waiting),
            'oldest_days': max((today - min(to_check)).days, 0) if to_check else None}


def registrations_waiting(rows, cohort_names):
    """`rows` are (cohort, active students, students registered for an open year)."""
    cohorts = [{'name': cohort_names.get(cohort, ''), 'students': students, 'registered': registered}
               for cohort, students, registered in rows]
    cohorts.sort(key=lambda c: (c['registered'] - c['students'], c['name']))
    return {'missing': sum(c['students'] - c['registered'] for c in cohorts), 'cohorts': cohorts}


def students_to_contact(cases, students, units, actor=None, cohorts=frozenset()):
    """One line per student, with their most serious and oldest case.

    A teacher sees the students of the classes they teach, and the cases they raised or were given.
    """
    ordered = sorted(cases, key=lambda c: (_MOST_SERIOUS_FIRST.get(c.severity, 3), c.created_at, c.id))
    first = {}
    for case in ordered:
        student = students.get(case.student_id)
        if student and (within(units, student.program_unit_id) or student.cohort_id in cohorts
                        or actor and actor in (case.assigned_to, case.created_by)):
            first.setdefault(case.student_id, case)
    return tuple(first.values())


def request_counts(counts):
    counts = Counter(counts)
    return {'new': counts['submitted'], 'in_review': counts['in_review'],
            'waiting_student': counts['action_required'], 'to_prepare': counts['approved']}


def lesson_line(lesson, courses):
    return {'id': lesson.id, 'offering_id': lesson.offering_id, 'course': courses[lesson.offering_id],
            'title': lesson.title, 'starts_at': lesson.starts_at, 'ends_at': lesson.ends_at}


def marks_to_complete(marked, students_of):
    """A test some students are marked for, and others not. One not started yet is no reproach."""
    tests = {}
    for offering, component, title, student in marked:
        tests.setdefault((offering, component, title), set()).add(student)
    lines = [{'offering_id': offering, 'title': title, 'missing': len(students_of.get(offering, frozenset()) - done)}
             for (offering, _, title), done in tests.items()]
    return sorted((line for line in lines if line['missing']), key=lambda x: (-x['missing'], x['title']))


def overdue_summary(rows):
    """Totals per currency, never mixed, and the students who have waited longest."""
    totals, students = {}, {}
    for row in rows:
        totals[row.currency] = [a + b for a, b in zip(totals.get(row.currency, [0] * len(row.by_age)), row.by_age)]
        line = students.setdefault(row.student_id, {'oldest_on': row.oldest_on, 'amounts': []})
        line['oldest_on'] = min(line['oldest_on'], row.oldest_on)
        line['amounts'].append({'currency': row.currency, 'overdue_minor': sum(row.by_age)})
    ordered = sorted(students.items(), key=lambda item: (item[1]['oldest_on'], item[0]))
    return {'students': len(students),
            'totals': [{'currency': currency, 'overdue_minor': sum(by_age), 'by_age': by_age}
                       for currency, by_age in sorted(totals.items())],
            'items': [{'student_id': student, **line} for student, line in ordered[:STUDENTS_ON_FIRST_SCREEN]]}


def registrations_without_fees(enrolled, scopes, charged):
    """Registered students nobody asked anything of, where the fees are already published."""
    return sum((programme, year) in scopes and registration not in charged
               for registration, programme, year in enrolled)


def course_list(lines):
    """How many in all, and the first ones to show."""
    return {'count': len(lines), 'items': lines[:COURSES_ON_FIRST_SCREEN]}


def marks_awaited(ended, now):
    """The exam that ended longest ago comes first."""
    days = {offering: max((now - at.replace(tzinfo=at.tzinfo or now.tzinfo)).days, 0) for offering, at in ended.items()}
    return sorted(days.items(), key=lambda item: (-item[1], item[0]))


def students_overview(rows, last_year):
    """`rows` are (cohort, active students, registered); `last_year` is None without a year to compare."""
    return {'active': sum(active for _, active, _ in rows), 'registered': sum(done for _, _, done in rows),
            'last_year': last_year}


def admissions_overview(applications, campaigns, admitted):
    mine = {a.id for a in applications if a.campaign_id in campaigns}
    return {'received': len(mine), 'admitted': len(mine & admitted)}


def money_overview(fees, received, received_before):
    """One line per currency: francs and dollars are never added."""
    asked = {currency: (total, settled) for currency, total, settled in fees}
    return [{'currency': c, 'asked_minor': asked.get(c, (0, 0))[0], 'settled_minor': asked.get(c, (0, 0))[1],
             'received_minor': received.get(c, 0), 'received_before_minor': received_before.get(c, 0)}
            for c in sorted({*asked, *received, *received_before})]


def published_courses(offerings):
    return [o.id for o in offerings if o.state == 'published']
