"""What a teacher's own courses ask of them. Read side only."""
from datetime import timedelta

from app.modules.access_control.application.contracts import Permission as P
from app.modules.daily_work.application.ports import Absences, CampusAccess, Copies, Courses, Marks
from app.modules.daily_work.domain.model import (
    DAYS_AHEAD, LESSONS_ON_FIRST_SCREEN, lesson_line, marks_to_complete)


class TeacherDayQueries:
    def __init__(self, campus: CampusAccess, courses: Courses, copies: Copies, marks: Marks, absences: Absences):
        self.campus = campus
        self.courses = courses
        self.copies = copies
        self.marks = marks
        self.absences = absences

    def cohorts(self, actor, institution):
        """The classes where this person teaches."""
        return frozenset(o.cohort_id for o in self.courses.taught_by(institution, actor))

    def of(self, actor, institution, rights, now):
        """None for someone in charge of no course. Never a colleague's course, whatever the function."""
        taught = self.courses.taught_by(institution, actor)
        if not taught:
            return None
        names, ids = {o.id: o.label for o in taught}, [o.id for o in taught]
        ahead = self.courses.lessons_between(institution, ids, now, now + timedelta(days=DAYS_AHEAD))
        view = {'courses': len(ids), 'lessons': [lesson_line(x, names) for x in ahead[:LESSONS_ON_FIRST_SCREEN]]}
        if rights.allows_somewhere(P.COURSES_LOGBOOK):
            view['reports'] = [lesson_line(x, names) for x in
                               self.courses.lessons_without_report(institution, ids, now)]
        if rights.allows_somewhere(P.WORK_VALIDATE):
            view['copies'] = [{**x.__dict__, 'course': names[x.offering_id]}
                              for x in self.copies.copies_to_grade(institution, ids)]
        if rights.allows_somewhere(P.MARKS_ENTER):
            view['marks'] = self._marks(institution, taught, ids, names)
        if rights.allows_somewhere(P.ATTENDANCE_ABSENCES_DECIDE):
            view['absences'] = [{'lesson_id': lesson, 'course': names[offering], 'requests': count}
                                for offering, lesson, count in self.absences.absences_to_decide(institution, ids)]
        return view

    def _marks(self, institution, taught, ids, names):
        students = self.campus.students_by_cohort(institution, {o.cohort_id for o in taught})
        lines = marks_to_complete(self.marks.marked_students(institution, ids),
                                  {o.id: students.get(o.cohort_id, frozenset()) for o in taught})
        return [{**line, 'course': names[line['offering_id']]} for line in lines]
