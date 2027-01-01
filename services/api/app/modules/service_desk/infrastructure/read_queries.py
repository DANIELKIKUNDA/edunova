from sqlalchemy import func, select

from app.modules.service_desk.application.read_models import OpenRequestView, StudentRequestView
from app.modules.service_desk.domain.model import RequestState
from app.modules.service_desk.domain.policies import OPEN_STATES
from app.modules.service_desk.infrastructure.sqlalchemy_repo import ServiceRequestRow
from app.shared.infrastructure.views import views


class SqlStudentRequestReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def of_student(self, institution_id, student_id, limit):
        with self.sessions() as s:
            return views(StudentRequestView, s.scalars(select(ServiceRequestRow).where(
                ServiceRequestRow.institution_id == institution_id, ServiceRequestRow.student_id == student_id)
                .order_by(ServiceRequestRow.created_at.desc(), ServiceRequestRow.id).limit(limit)))

    def open_counts(self, institution_id):
        with self.sessions() as s:
            return dict(s.execute(select(ServiceRequestRow.state, func.count()).where(
                ServiceRequestRow.institution_id == institution_id, ServiceRequestRow.state.in_(OPEN_STATES))
                .group_by(ServiceRequestRow.state)).tuples().all())

    def open(self, institution_id, limit):
        """What the staff can move forward first, then what waits for the student; oldest first."""
        waits = ServiceRequestRow.state == RequestState.ACTION_REQUIRED.value
        with self.sessions() as s:
            return views(OpenRequestView, s.scalars(select(ServiceRequestRow).where(
                ServiceRequestRow.institution_id == institution_id, ServiceRequestRow.state.in_(OPEN_STATES))
                .order_by(waits, ServiceRequestRow.created_at, ServiceRequestRow.id).limit(limit)))
