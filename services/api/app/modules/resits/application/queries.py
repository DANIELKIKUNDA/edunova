"""Read side of resits: nothing here writes."""
from app.modules.access_control.application.contracts import Permission as P
from app.modules.resits.application.access import ResitAccess
from app.modules.resits.application.ports import Retakes
from app.modules.resits.domain.policies import (
    awaited_registrations, ensure_allowed, ensure_student, found, latest_sitting)
from app.modules.student_holds.application.contracts import Process
from app.modules.student_holds.application.ports import StudentHolds


class ResitQueries:
    def __init__(self, repo, access: ResitAccess, retakes: Retakes, students, holds: StudentHolds, people):
        self.repo = repo
        self.access = access
        self.retakes = retakes
        self.students = students
        self.holds = holds
        self.people = people

    def _line(self, course, entries):
        return {'course': course, 'students': len(entries), 'filled': sum(e.is_filled for e in entries)}

    def sessions(self, actor, institution):
        """The sheets this person may see: a promotion for the office, their own courses for teachers."""
        member = self.access.member(actor, institution)
        shown = []
        for session in self.repo.sessions(institution):
            office = self.access.over_cohort(member, institution, session.cohort_id, P.JURY_VIEW)
            courses = [c for c in self.repo.courses(session.id)
                       if office or self.access.over_course(member, institution, session, c, P.MARKS_ENTER)]
            if courses:
                cohort = self.access.campus.cohort_label(institution, session.cohort_id)
                shown.append({'session': session, 'cohort': cohort.name if cohort else '',
                              'courses': [self._line(c, self.repo.entries(c.id)) for c in courses]})
        return shown

    def sheet(self, actor, institution, course_id):
        course = found(self.repo.course(institution, course_id))
        session = self.repo.session(institution, course.session_id)
        member = self.access.member(actor, institution)
        may = {name: self.access.over_course(member, institution, session, course, permission) for name, permission in
               (('enter', P.MARKS_ENTER), ('plan', P.MARKS_EXAMS), ('publish', P.MARKS_PUBLISH))}
        ensure_allowed(may['enter'] or self.access.over_cohort(member, institution, session.cohort_id, P.JURY_VIEW))
        lines = []
        for entry in self.repo.entries(course.id):
            person = self.people(institution, entry.student_account_id)
            lines.append({'entry': entry, 'name': person['display_name'] or '', 'matricule': person['matricule'] or '',
                          'retained': session.retained(entry) if entry.is_filled else None,
                          'passed': session.is_passed(entry) if entry.is_filled else None})
        return {'session': session, 'course': course, 'may': may, 'lines': sorted(lines, key=lambda x: x['name'])}

    def mine(self, actor, institution):
        """A student sees the date at once, and the mark once it is published."""
        ensure_student(self.access.member(actor, institution))
        student = self.students.by_account(institution, actor)
        if not student:
            return {'resits': [], 'owed': []}
        self.holds.ensure_clear(institution, student.id, Process.MARKS)
        return {'resits': [{'session': s, 'course': c, 'entry': e,
                            'retained': s.retained(e) if c.is_published else None,
                            'passed': s.is_passed(e) if c.is_published else None}
                           for s, c, e in self.repo.of_student(student.id)],
                'owed': self.retakes.owed(institution, student.id)}


class ResitsForJury:
    """What a jury asks: its sitting, and the marks it must still wait for."""

    def __init__(self, repo):
        self.repo = repo

    def _sessions(self, institution_id, cohort_id, academic_year_id):
        return [s for s in self.repo.sessions(institution_id)
                if s.cohort_id == cohort_id and s.academic_year_id == academic_year_id]

    def has_resits(self, institution_id, cohort_id, academic_year_id):
        return bool(self._sessions(institution_id, cohort_id, academic_year_id))

    def opened_from(self, jury_session_id):
        return bool(self.repo.of_jury(jury_session_id))

    def latest_sitting(self, institution_id, cohort_id, academic_year_id, semesters):
        return latest_sitting(self._sessions(institution_id, cohort_id, academic_year_id), semesters)

    def awaited(self, student_id, sitting):
        return awaited_registrations(self.repo.of_student(student_id), sitting)
