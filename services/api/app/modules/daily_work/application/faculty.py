"""What a dean or an academic secretary follows: courses and juries. Read side only."""
from collections import Counter
from datetime import timedelta

from app.modules.access_control.application.contracts import Permission as P
from app.modules.daily_work.application.ports import AccountNames, CampusAccess, Courses, Juries, Marks
from app.modules.daily_work.domain.model import (
    MARKS_DAYS_AFTER_PERIOD, REPORT_DAYS_ALLOWED, course_list, marks_awaited, somewhere, within)


class FacultyDayQueries:
    def __init__(self, campus: CampusAccess, courses: Courses, marks: Marks, juries: Juries, accounts: AccountNames):
        self.campus = campus
        self.courses = courses
        self.marks = marks
        self.juries = juries
        self.accounts = accounts

    def courses_of(self, institution, units, now):
        """Who is missing, which marks are awaited, which lessons nobody wrote down. Never a mark."""
        if not somewhere(units):
            return None
        programmes = self.campus.cohort_programmes(institution)
        periods = self.campus.current_period_ids(institution, now.date() - timedelta(days=MARKS_DAYS_AFTER_PERIOD))
        offerings = {o.id: o for o in self.courses.offerings_of_periods(institution, periods)
                     if within(units, programmes.get(o.cohort_id))}
        ids = list(offerings)
        teachers = self.courses.teachers_of(institution, ids)
        awaited = marks_awaited(self.marks.exams_without_results(institution, ids, now), now)
        unwritten = Counter(x.offering_id for x in self.courses.lessons_without_report(
            institution, ids, now - timedelta(days=REPORT_DAYS_ALLOWED)))
        cohorts = self.campus.cohort_names(institution)
        names = self.accounts.names({a for o in (*dict(awaited), *unwritten) for a in teachers.get(o, ())})

        def line(offering_id, **more):
            offering = offerings[offering_id]
            return {'offering_id': offering_id, 'course': offering.label, 'cohort': cohorts.get(offering.cohort_id),
                    'teachers': [names[a] for a in teachers.get(offering_id, ()) if names.get(a)], **more}
        return {
            'without_teacher': course_list([line(o) for o in ids if o not in teachers]),
            'marks_awaited': course_list([line(o, days=days) for o, days in awaited]),
            'unwritten_lessons': course_list([line(o, lessons=n) for o, n in unwritten.most_common()]),
        }

    def juries_of(self, actor, institution, units):
        if not somewhere(units):
            return None
        programmes, cohorts = self.campus.cohort_programmes(institution), self.campus.cohort_names(institution)
        return [{'id': j.id, 'name': j.name, 'cohort': cohorts.get(j.cohort_id), 'step': j.step, 'files': j.files,
                 'files_to_vote': j.files_to_vote, 'my_votes_awaited': j.my_votes_awaited,
                 'files_waiting': j.files_waiting}
                for j in self.juries.in_progress(institution, actor) if within(units, programmes.get(j.cohort_id))]
