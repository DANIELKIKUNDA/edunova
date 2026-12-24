"""Campus event registration over the *existing* academic calendar.

The event parent row is locked before capacity / enrollment mutations in PG;
SQLite tests only validate sequential behavior, not PostgreSQL concurrency.
"""
from __future__ import annotations

from datetime import UTC, datetime
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, func, select
from sqlalchemy.orm import Mapped, mapped_column
from app.shared.infrastructure.database import Base
from app.modules.campus_operations.application.read_ports import CalendarPort
from app.modules.campus_services.domain.policies import (ensure_capacity_covers_registrations,
    ensure_event_capacity_configurable, ensure_event_open_to_registration, ensure_not_already_registered,
    ensure_seat_left, event_registration_is_open)


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class CampusEventRegistrationRow(Base):
    __tablename__ = 'campus_event_registrations'
    __table_args__ = (
        UniqueConstraint('event_id', 'account_id', name='uq_campus_event_account'),
        CheckConstraint("state IN ('registered','cancelled')", name='ck_campus_event_registration_state'),
        CheckConstraint('row_version >= 1', name='ck_campus_event_registration_version'),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(64), index=True)
    event_id: Mapped[str] = mapped_column(String(64), ForeignKey('campus_calendar_events.id'), index=True)
    account_id: Mapped[str] = mapped_column(String(64), index=True)
    state: Mapped[str] = mapped_column(String(24), nullable=False)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SqlCampusEventRegistrationRepository:
    def __init__(self, sf, calendar: CalendarPort):
        self.sf = sf
        self.calendar = calendar

    @staticmethod
    def _serialize(row):
        return {'id': row.id, 'institution_id': row.institution_id, 'event_id': row.event_id,
                'account_id': row.account_id, 'state': row.state,
                'row_version': row.row_version,
                'created_at': _utc(row.created_at).isoformat(),
                'updated_at': _utc(row.updated_at).isoformat()}

    def list_for_account(self, institution, account):
        with self.sf() as session:
            rows = session.scalars(select(CampusEventRegistrationRow).where(
                CampusEventRegistrationRow.institution_id == institution,
                CampusEventRegistrationRow.account_id == account)
                .order_by(CampusEventRegistrationRow.created_at.desc()).limit(250)).all()
            return [self._serialize(row) for row in rows]

    def summaries(self, institution, event_ids, account, now):
        if not event_ids:
            return {}
        with self.sf() as session:
            events = self.calendar.by_ids(institution, event_ids)
            counts = dict(session.execute(select(
                CampusEventRegistrationRow.event_id, func.count(CampusEventRegistrationRow.id))
                .where(CampusEventRegistrationRow.institution_id == institution,
                       CampusEventRegistrationRow.event_id.in_(event_ids),
                       CampusEventRegistrationRow.state == 'registered')
                .group_by(CampusEventRegistrationRow.event_id)).all())
            mine = {row.event_id: self._serialize(row) for row in session.scalars(
                select(CampusEventRegistrationRow).where(
                    CampusEventRegistrationRow.institution_id == institution,
                    CampusEventRegistrationRow.event_id.in_(event_ids),
                    CampusEventRegistrationRow.account_id == account)).all()}
            return {event.id: {
                'registration_capacity': event.registration_capacity,
                'registrations_count': counts.get(event.id, 0),
                'registration_open': event_registration_is_open(event.kind, event.state,
                   _utc(event.starts_at), event.registration_capacity, counts.get(event.id, 0), now),
                'my_registration': mine.get(event.id),
            } for event in events}

    def configure(self, institution, event_id, expected_version, capacity, now):
        with self.sf.begin() as session:
            row = self.calendar.event(session, institution, event_id, lock=True)
            if row is None:
                raise ValueError('campus_event_not_found')
            if row.row_version != expected_version:
                raise ValueError('campus_event_concurrent_conflict')
            ensure_event_capacity_configurable(row.kind, row.state, _utc(row.starts_at), now)
            occupied = session.scalar(select(func.count(CampusEventRegistrationRow.id)).where(
                CampusEventRegistrationRow.event_id == row.id,
                CampusEventRegistrationRow.institution_id == institution,
                CampusEventRegistrationRow.state == 'registered')) or 0
            ensure_capacity_covers_registrations(capacity, occupied)
            version = self.calendar.set_registration_capacity(session, row.id, capacity, now)
            return {'event_id': row.id, 'registration_capacity': capacity,
                    'row_version': version, 'registrations_count': occupied}

    def join(self, institution, event_id, account, now, registration_id):
        with self.sf.begin() as session:
            event = self.calendar.event(session, institution, event_id, lock=True)
            if event is None:
                raise ValueError('campus_event_registration_unavailable')
            ensure_event_open_to_registration(event.kind, event.state, _utc(event.starts_at),
                                              event.registration_capacity, now)
            prior = session.scalar(select(CampusEventRegistrationRow).where(
                CampusEventRegistrationRow.event_id == event_id,
                CampusEventRegistrationRow.account_id == account).with_for_update())
            ensure_not_already_registered(prior.state if prior is not None else None)
            occupied = session.scalar(select(func.count(CampusEventRegistrationRow.id)).where(
                CampusEventRegistrationRow.event_id == event_id,
                CampusEventRegistrationRow.institution_id == institution,
                CampusEventRegistrationRow.state == 'registered')) or 0
            ensure_seat_left(occupied, event.registration_capacity)
            if prior is not None:
                prior.state = 'registered'
                prior.row_version += 1
                prior.updated_at = now
                row = prior
            else:
                row = CampusEventRegistrationRow(id=registration_id, institution_id=institution,
                    event_id=event_id, account_id=account, state='registered', row_version=1,
                    created_at=now, updated_at=now)
                session.add(row)
            session.flush()
            return self._serialize(row)

    def cancel(self, institution, event_id, account, expected_version, now):
        with self.sf.begin() as session:
            # Lock event before registration in the same order as join/configure.
            event = self.calendar.event(session, institution, event_id, lock=True)
            if event is None:
                raise ValueError('campus_event_not_found')
            row = session.scalar(select(CampusEventRegistrationRow).where(
                CampusEventRegistrationRow.institution_id == institution,
                CampusEventRegistrationRow.event_id == event_id,
                CampusEventRegistrationRow.account_id == account).with_for_update())
            if row is None:
                raise ValueError('campus_event_registration_not_found')
            if row.state != 'registered' or row.row_version != expected_version:
                raise ValueError('campus_event_registration_concurrent_conflict')
            # Cancellation remains possible even after an event is cancelled.
            row.state = 'cancelled'
            row.row_version += 1
            row.updated_at = now
            session.flush()
            return self._serialize(row)
