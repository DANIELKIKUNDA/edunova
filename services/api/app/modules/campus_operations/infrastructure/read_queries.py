from dataclasses import fields

from sqlalchemy import func, select

from app.modules.campus_operations.application.read_models import (
    AttendanceRecordView, AttendanceSessionView, CalendarEventView)
from app.modules.campus_operations.infrastructure.sqlalchemy_repo import (
    AbsenceRequestRow, AttendanceRecordRow, AttendanceSessionRow, CalendarEventRow)
from app.shared.infrastructure.views import chunks, view, views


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

    def statuses_of_student(self, institution_id, account_id):
        with self.sessions() as s:
            return tuple(s.scalars(select(AttendanceRecordRow.status).join(
                AttendanceSessionRow, AttendanceSessionRow.id == AttendanceRecordRow.attendance_session_id).where(
                AttendanceRecordRow.institution_id == institution_id,
                AttendanceRecordRow.student_account_id == account_id,
                AttendanceSessionRow.state == 'closed')))

    def closed_sessions(self, institution_id, offering_ids):
        with self.sessions() as s:
            return views(AttendanceSessionView, s.scalars(select(AttendanceSessionRow).where(
                AttendanceSessionRow.institution_id == institution_id,
                AttendanceSessionRow.offering_id.in_(offering_ids),
                AttendanceSessionRow.state == 'closed')).all())

    def absences_to_decide(self, institution_id, offering_ids):
        """(course, lesson, how many explanations wait for an answer)."""
        with self.sessions() as s:
            return tuple(s.execute(select(
                AttendanceSessionRow.offering_id, AttendanceSessionRow.teaching_session_id, func.count(AbsenceRequestRow.id))
                .join(AbsenceRequestRow, AbsenceRequestRow.attendance_session_id == AttendanceSessionRow.id)
                .where(AttendanceSessionRow.institution_id == institution_id,
                       AttendanceSessionRow.offering_id.in_(offering_ids), AbsenceRequestRow.state == 'pending')
                .group_by(AttendanceSessionRow.offering_id, AttendanceSessionRow.teaching_session_id)
                .order_by(AttendanceSessionRow.teaching_session_id)).tuples().all())

    def records_of(self, session_ids, institution_id=None):
        if not session_ids:
            return ()
        criteria = [AttendanceRecordRow.attendance_session_id.in_(session_ids)]
        if institution_id is not None:
            criteria.append(AttendanceRecordRow.institution_id == institution_id)
        with self.sessions() as s:
            return views(AttendanceRecordView, s.scalars(select(AttendanceRecordRow).where(*criteria)).all())


class SqlCalendarAdapter:
    def __init__(self, sessions):
        self.sessions = sessions

    def event(self, transaction, institution_id, event_id, *, lock=False):
        query = select(CalendarEventRow).where(
            CalendarEventRow.id == event_id, CalendarEventRow.institution_id == institution_id)
        return view(CalendarEventView, transaction.scalar(query.with_for_update() if lock else query))

    def by_ids(self, institution_id, event_ids):
        found = []
        with self.sessions() as s:
            for part in chunks(event_ids):
                found += s.scalars(select(CalendarEventRow).where(
                    CalendarEventRow.institution_id == institution_id, CalendarEventRow.id.in_(part))).all()
            return views(CalendarEventView, sorted(found, key=lambda row: (row.starts_at, row.id)))

    def upcoming_scheduled_ids(self, institution_id, now, kinds):
        with self.sessions() as s:
            return tuple(s.scalars(select(CalendarEventRow.id).where(
                *self._scheduled(institution_id), CalendarEventRow.kind.in_(kinds), CalendarEventRow.ends_at > now)
                .order_by(CalendarEventRow.starts_at, CalendarEventRow.id)).all())

    def any_scheduled_ending_after(self, transaction, institution_id, event_ids, now):
        return self._any(transaction, institution_id, event_ids, CalendarEventRow.ends_at > now)

    def any_scheduled_overlapping(self, transaction, institution_id, event_ids, starts_at, ends_at):
        return self._any(transaction, institution_id, event_ids,
                         CalendarEventRow.starts_at < ends_at, CalendarEventRow.ends_at > starts_at)

    def set_registration_capacity(self, transaction, event_id, capacity, now):
        row = transaction.get(CalendarEventRow, event_id)
        row.registration_capacity = capacity
        row.row_version += 1
        row.updated_at = now
        transaction.flush()
        return row.row_version

    def _any(self, transaction, institution_id, event_ids, *criteria):
        return any(transaction.scalar(select(CalendarEventRow.id).where(
            *self._scheduled(institution_id), CalendarEventRow.id.in_(part), *criteria).limit(1))
            for part in chunks(event_ids))

    @staticmethod
    def _scheduled(institution_id):
        return CalendarEventRow.institution_id == institution_id, CalendarEventRow.state == 'scheduled'
