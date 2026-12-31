from sqlalchemy import select

from app.modules.applications.application.read_models import SubmittedApplicationView
from app.modules.applications.infrastructure.sqlalchemy_repo import CandidateApplicationRow as Row


class SqlApplicationReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def submitted(self, institution_id):
        with self.sessions() as s:
            return tuple(SubmittedApplicationView(*row) for row in s.execute(select(
                Row.id, Row.campaign_id, Row.submitted_at).where(
                Row.institution_id == institution_id, Row.state == 'submitted')))
