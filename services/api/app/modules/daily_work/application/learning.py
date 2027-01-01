"""What the day asks of a student, in their own courses and their own file. Read side only."""
from datetime import timedelta

from app.modules.daily_work.application.ports import CampusAccess, Copies, Courses, Marks, OwnFile, Results
from app.modules.daily_work.domain.model import (
    DAYS_AHEAD, EXAM_DAYS_AHEAD, LESSONS_ON_FIRST_SCREEN, RESULT_DAYS_SHOWN, lesson_line)


class StudentDayQueries:
    def __init__(self, campus: CampusAccess, courses: Courses, copies: Copies, marks: Marks,
                 results: Results, own_file: OwnFile):
        self.campus = campus
        self.courses = courses
        self.copies = copies
        self.marks = marks
        self.results = results
        self.own_file = own_file

    def of(self, actor, institution, now):
        followed = self.courses.followed_by_cohorts(institution, self.campus.enrolled_cohort_ids(institution, actor))
        names, ids = {o.id: o.label for o in followed}, [o.id for o in followed]
        named = lambda rows: [{**x.__dict__, 'course': names[x.offering_id]} for x in rows]
        ahead = self.courses.lessons_between(institution, ids, now, now + timedelta(days=DAYS_AHEAD))
        file = self.own_file.my_attention(actor, institution)
        return {
            'lessons': [lesson_line(x, names) for x in ahead[:LESSONS_ON_FIRST_SCREEN]],
            'works': named(self.copies.works_to_hand_in(institution, ids, actor, now)),
            'exams': named(self.marks.exams_between(institution, ids, now, now + timedelta(days=EXAM_DAYS_AHEAD))),
            'results': self._results(institution, file, names, now),
            'attention': file['points'] if file else [],
        }

    def _results(self, institution, file, names, now):
        """Nothing at all while a hold keeps the student from their marks."""
        if not file or file['marks_hidden']:
            return []
        found = self.results.results_since(institution, file['student_id'], now - timedelta(days=RESULT_DAYS_SHOWN))
        return [{'offering_id': r.offering_id, 'course': names[r.offering_id], 'percent': r.percent}
                for r in found if r.offering_id in names]
