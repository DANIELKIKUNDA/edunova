"""What juries publish about the courses to take again. Nothing here writes, nor checks who asks."""
from app.modules.jury.application.read_models import OwedCourses, RetakeCourse, RetakeSession
from app.modules.jury.application.access import require_session
from app.modules.jury.application.transcripts import Transcripts
from app.modules.jury.domain.model import must_take_again
from app.modules.jury.domain.policies import ensure_ready_for_resits, latest_decisions


class JuryRetakes:
    def __init__(self, repo, students, academic, results):
        self.repo = repo
        self.students = students
        self.results = results
        self.transcripts = Transcripts(students, academic, results)

    def scope(self, institution_id, session_id):
        return require_session(self.repo, institution_id, session_id).cohort_id

    def of_session(self, institution_id, session_id):
        """The courses each student failed, once the decisions are official."""
        session = require_session(self.repo, institution_id, session_id)
        ensure_ready_for_resits(session)
        courses = []
        for outcome in self.repo.outcomes(session_id):
            if not must_take_again(outcome.decision):
                continue
            student = self.students.get(outcome.student_id)
            given = {r.course_registration_id: r.offering_id
                     for r in self.results.results_of_student(institution_id, student.id)}
            # Judged with the marks of today: a course passed since is not taken again.
            courses += [RetakeCourse(student.id, student.account_id, c.id, c.curriculum_course_id, given[c.id],
                                     c.course_title, mark.mark)
                        for c, mark in self.transcripts.to_take_again(session, student.id, today=True)]
        return RetakeSession(session.id, session.cohort_id, session.academic_year_id, session.semesters, session.sitting,
                             session.rules.pass_mark, tuple(courses))

    def owed(self, institution_id, student_id):
        """What a student still has to pass after the last official decision on each year."""
        found = []
        for session, outcome in latest_decisions(self.repo.published_decisions(institution_id, student_id)):
            if session.rules and must_take_again(outcome.decision):
                courses = self.transcripts.to_take_again(session, student_id, today=True)
                if courses:
                    found.append(OwedCourses(session.name, outcome.decision.value, tuple(
                        (c.course_title, float(c.credits or 0), m.mark) for c, m in courses)))
        return tuple(found)
