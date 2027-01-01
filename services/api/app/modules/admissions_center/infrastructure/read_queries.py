from sqlalchemy import select

from app.modules.admissions_center.domain.model import ReviewState
from app.modules.admissions_center.domain.policies import review_stage
from app.modules.admissions_center.infrastructure.sqlalchemy_repo import AdmissionReviewRow as Row


class SqlAdmissionFileReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def stages(self, institution_id):
        """What each application still needs; one never opened is absent."""
        with self.sessions() as s:
            return {application: review_stage(state) for application, state in s.execute(
                select(Row.application_id, Row.state).where(Row.institution_id == institution_id))}

    def admitted(self, institution_id):
        with self.sessions() as s:
            return frozenset(s.scalars(select(Row.application_id).where(
                Row.institution_id == institution_id, Row.state == ReviewState.ADMITTED.value)))
