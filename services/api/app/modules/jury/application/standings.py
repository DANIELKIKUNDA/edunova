"""What the juries of a year decided for a student. Nothing here writes, nor checks who asks."""
from app.modules.jury.application.read_models import YearStanding
from app.modules.jury.application.transcripts import Transcripts
from app.modules.jury.domain.model import is_settled, must_take_again
from app.modules.jury.domain.policies import (
    begins_programme, decisions_by_semester, ends_programme, not_earned, registered_courses, semesters_of_level, year_result, year_verdict)


class JuryStandings:
    def __init__(self, repo, students, academic, results, campus, resits):
        self.resits = resits
        self.repo = repo
        self.students = students
        self.academic = academic
        self.campus = campus
        self.transcripts = Transcripts(students, academic, results)

    def _final(self, judged):
        """Once resits exist, « to take again » is no longer the last word: the next jury is."""
        return {s: (session, outcome) for s, (session, outcome) in judged.items()
                if not (must_take_again(outcome.decision) and not is_settled(outcome.decision)
                        and self.resits.opened_from(session.id))}

    def of_year(self, institution_id, registration):
        """`registration` is the one of the year that ends."""
        cohort = self.campus.cohort_label(institution_id, registration.cohort_id)
        semesters = semesters_of_level(self.academic.courses(registration.curriculum_id), cohort.code if cohort else None)
        judged = decisions_by_semester(
            [(s, o) for s, o in self.repo.published_decisions(institution_id, registration.student_id)
             if s.cohort_id == registration.cohort_id and s.academic_year_id == registration.academic_year_id
             and s.curriculum_id == registration.curriculum_id], semesters)
        courses = registered_courses([registration], self.students.course_registrations(registration.student_id))
        failed = {s.id: {c.id for c, _ in self.transcripts.to_take_again(s, registration.student_id, today=True)}
                  for s, _ in judged.values() if s.rules}
        earned = set()
        for course in courses:
            session = judged[course.semester][0] if course.semester in judged else None
            if course.id not in failed[session.id] if session and session.rules else not not_earned(course):
                earned.add(course.id)
        average, weight, honour, scale = year_result(judged)
        return YearStanding(year_verdict(self._final(judged), semesters), tuple(sorted({s.name for s, _ in judged.values()})),
                            frozenset(earned), average, weight, honour, scale,
                            tuple(sorted({o.evidence_hash for _, o in judged.values()})))

    def ends_programme(self, institution_id, cohort_id, curriculum_id):
        return ends_programme(*self._programme(institution_id, cohort_id, curriculum_id))

    def begins_programme(self, institution_id, cohort_id, curriculum_id):
        return begins_programme(*self._programme(institution_id, cohort_id, curriculum_id))

    def _programme(self, institution_id, cohort_id, curriculum_id):
        cohort = self.campus.cohort_label(institution_id, cohort_id)
        return self.academic.courses(curriculum_id), cohort.code if cohort else None
