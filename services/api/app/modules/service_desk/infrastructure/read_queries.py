from sqlalchemy import select

from app.modules.service_desk.application.read_models import StudentRequestView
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
