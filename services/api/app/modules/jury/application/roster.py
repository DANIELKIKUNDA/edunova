"""Who a session judges."""
from app.modules.jury.domain.policies import is_in_scope, prior_sessions, session_registrations, students_who_passed


class Roster:
    def __init__(self, repo, students):
        self.repo = repo
        self.students = students

    def already_passed(self, session):
        """Students an earlier session of the same year and semesters declared successful."""
        earlier = prior_sessions(session, self.repo.list_sessions(session.institution_id))
        return students_who_passed(o for s in earlier for o in self.repo.outcomes(s.id))

    def expected(self, session):
        passed = self.already_passed(session)
        return [s for s in self.students.list_by_institution(session.institution_id)
                if s.id not in passed and is_in_scope(s, session, session.institution_id)
                and session_registrations(session, self.students.registrations(s.id))]
