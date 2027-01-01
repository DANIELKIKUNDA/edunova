"""Account-scoped evidence for Campus alerts (no cross-tenant aggregation).

Queries are deliberately scoped by *both* tenant and authenticated account,
including for university administrators. No notification delivery is attempted.
"""
from __future__ import annotations

from sqlalchemy import select
from app.modules.campus_services.infrastructure.physical_library_repo import PhysicalLoanRow
from app.modules.campus_services.infrastructure.sqlalchemy_repo import CampusBookingRow
from app.modules.campus_services.infrastructure.event_registration_repo import CampusEventRegistrationRow
from app.modules.campus_operations.application.read_ports import CalendarPort
from app.modules.campus_services.domain.policies import event_raises_alerts


class SqlCampusAlertsRepository:
    def __init__(self, sf, calendar: CalendarPort):
        self.sf = sf
        self.calendar = calendar

    def evidence(self, institution: str, account: str):
        with self.sf() as s:
            loans = s.scalars(select(PhysicalLoanRow).where(
                PhysicalLoanRow.institution_id == institution,
                PhysicalLoanRow.borrower_account_id == account,
                PhysicalLoanRow.returned_at.is_(None))
                .order_by(PhysicalLoanRow.due_at, PhysicalLoanRow.id).limit(100)).all()
            bookings = s.scalars(select(CampusBookingRow).where(
                CampusBookingRow.institution_id == institution,
                CampusBookingRow.requested_by == account,
                CampusBookingRow.state == 'cancelled',
                CampusBookingRow.cancellation_reason == 'resource_maintenance')
                .order_by(CampusBookingRow.updated_at.desc()).limit(100)).all()
            registered = s.scalars(select(CampusEventRegistrationRow.event_id).where(
                CampusEventRegistrationRow.institution_id == institution,
                CampusEventRegistrationRow.account_id == account,
                CampusEventRegistrationRow.state == 'registered')).all()
            events = sorted((e for e in self.calendar.by_ids(institution, registered)
                             if event_raises_alerts(e.kind, e.state)),
                            key=lambda e: e.starts_at, reverse=True)[:100]
            # Plain internal tuples. The public response never exposes account IDs.
            return ([(x.id, x.due_at) for x in loans],
                    [(x.id, x.ends_at, x.updated_at) for x in bookings],
                    [(e.id, e.starts_at, e.ends_at, e.state) for e in events])
