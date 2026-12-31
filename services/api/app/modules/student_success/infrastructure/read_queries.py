from sqlalchemy import select

from app.modules.student_success.application.read_models import OpenCaseView
from app.modules.student_success.domain.model import NEEDS_CONTACT
from app.modules.student_success.infrastructure.sqlalchemy_repo import SuccessCaseRow as Row
from app.shared.infrastructure.views import views


class SqlFollowUpReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def open_cases(self, institution_id):
        with self.sessions() as s:
            return views(OpenCaseView, s.scalars(select(Row).where(
                Row.institution_id == institution_id, Row.state.in_(NEEDS_CONTACT)).order_by(Row.id)))
