"""Read side of the jury: nothing here writes."""
from app.modules.jury.application.access import require_officer, require_session


class JuryQueries:
    def __init__(self, repo, campus):
        self.repo = repo
        self.campus = campus

    def get(self, actor, institution, session_id):
        require_officer(self.campus, institution, actor)
        return require_session(self.repo, institution, session_id)

    def outcomes(self, actor, institution, session_id):
        self.get(actor, institution, session_id)
        return self.repo.outcomes(session_id)
