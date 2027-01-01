"""Assembles a student's transcript from the published results of other contexts."""
from dataclasses import replace

from app.modules.jury.domain.lmd import course_mark, failed_courses, transcript
from app.modules.jury.domain.policies import (
    evidence_hash, known_at, registered_courses, session_registrations, titles_without_mark, was_marked)
from app.modules.student_records.application.contracts import CourseRegistrationState as State


class Transcripts:
    """A session sees the marks of its own sitting: a later resit never rewrites an earlier decision."""

    def __init__(self, students, academic, results, resits=None):
        self.students = students
        self.academic = academic
        self.results = results
        self.resits = resits

    def of_student(self, session, student_id):
        return transcript(session.rules, [mark for _, mark in self._marks(session, student_id, session.sitting)],
                          session.min_credits)

    def _marks(self, session, student_id, sitting):
        courses, known = self._courses(session, student_id, sitting)
        units = {c.id: c.ue_code for c in self.academic.courses(session.curriculum_id)}
        return [(c, course_mark(session.rules, code=c.course_code or c.course_title, title=c.course_title,
                                semester=c.semester,
                                unit=units.get(c.curriculum_course_id) or c.course_code or c.course_title,
                                credits=c.credits, state=c.state.value,
                                percent=known[c.id].percent if c.id in known else None))
                for c in courses]

    def _courses(self, session, student_id, sitting):
        registrations = session_registrations(session, self.students.registrations(student_id))
        courses = registered_courses(registrations, self.students.course_registrations(student_id))
        if not self.results:
            return courses, {}
        known = known_at(self.results.attempts_of_student(session.institution_id, student_id), sitting)
        awaited = self.resits.awaited(student_id, sitting) if self.resits and sitting is not None else ()
        known = {id: result for id, result in known.items() if id not in awaited}
        return [self._as_known(c, known, awaited) for c in courses], known

    @staticmethod
    def _as_known(course, known, awaited):
        if not was_marked(course):
            return course
        if course.id in awaited:
            return replace(course, state=State.ENROLLED)
        if course.id not in known:
            return course
        return replace(course, state=State.VALIDATED if known[course.id].passed else State.FAILED)

    def courses(self, session, student_id):
        return self._courses(session, student_id, session.sitting)[0]

    def to_take_again(self, session, student_id, *, today=False):
        """(registration, mark) of the courses not passed, at this sitting or with every mark known today."""
        marks = self._marks(session, student_id, None if today else session.sitting)
        failed = failed_courses(session.rules, transcript(session.rules, [m for _, m in marks], session.min_credits))
        return [(course, mark) for course, mark in marks if any(mark is f for f in failed)]

    def missing(self, session, student_id):
        """The courses judged by this session whose final mark has not arrived."""
        if not session.rules:
            return titles_without_mark(self.courses(session, student_id))
        return [c.title for s in self.of_student(session, student_id).semesters for u in s.units
                for c in u.courses if c.pending]

    def evidence(self, session, student_id):
        """Fingerprint of everything the decision rests on."""
        return evidence_hash(session, self.courses(session, student_id),
                             self.of_student(session, student_id) if session.rules else None)
