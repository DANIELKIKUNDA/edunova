from dataclasses import fields

from sqlalchemy import select

from app.modules.campus_operations.application.read_models import AttendanceRecordView
from app.modules.campus_operations.infrastructure.sqlalchemy_repo import AttendanceRecordRow, AttendanceSessionRow


class SqlAttendanceReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def closed_session_ids(self, institution_id, offering_id=None):
        criteria = [AttendanceSessionRow.institution_id == institution_id, AttendanceSessionRow.state == 'closed']
        if offering_id is not None:
            criteria.append(AttendanceSessionRow.offering_id == offering_id)
        with self.sessions() as s:
            return tuple(s.scalars(select(AttendanceSessionRow.id).where(*criteria)).all())

    def records(self, institution_id, session_ids, accounts=None):
        if not session_ids or (accounts is not None and not accounts):
            return ()
        criteria = [AttendanceRecordRow.institution_id == institution_id,
                    AttendanceRecordRow.attendance_session_id.in_(session_ids)]
        if accounts is not None:
            criteria.append(AttendanceRecordRow.student_account_id.in_(accounts))
        with self.sessions() as s:
            rows = s.scalars(select(AttendanceRecordRow).where(*criteria)).all()
            return tuple(AttendanceRecordView(**{f.name: getattr(row, f.name) for f in fields(AttendanceRecordView)})
                         for row in rows)
