"""Assembles a student's transcript from the published results of other contexts."""
from app.modules.jury.domain.lmd import course_mark, transcript
from app.modules.jury.domain.policies import evidence_hash, registered_courses, session_registrations, titles_without_mark


class Transcripts:
    def __init__(self, students, academic, results):
        self.students = students
        self.academic = academic
        self.results = results

    def of_student(self, session, student_id):
        courses = self.courses(session, student_id)
        units = {c.id: c.ue_code for c in self.academic.courses(session.curriculum_id)}
        percents = {r.course_registration_id: r.percent
                    for r in self.results.results_of_student(session.institution_id, student_id)}
        return transcript(session.rules, [
            course_mark(session.rules, code=c.course_code or c.course_title, title=c.course_title,
                        semester=c.semester, unit=units.get(c.curriculum_course_id) or c.course_code or c.course_title,
                        credits=c.credits, state=c.state.value, percent=percents.get(c.id))
            for c in courses], session.min_credits)

    def courses(self, session, student_id):
        registrations = session_registrations(session, self.students.registrations(student_id))
        return registered_courses(registrations, self.students.course_registrations(student_id))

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
