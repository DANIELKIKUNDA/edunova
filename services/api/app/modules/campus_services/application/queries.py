"""Read side of campus_services: never writes."""
from __future__ import annotations
import uuid
from datetime import timedelta, timezone
from app.modules.access_control.application.contracts import Permission as P, may
from app.modules.campus_services.application.ports import CampusAccess
from app.modules.campus_services.domain.model import CampusResource, CampusBooking, ResourceKind, BookingState, MaintenanceTicket, MaintenanceState


class CampusServicesQueries:
    def __init__(self, repo, campus: CampusAccess, now, audit=None):
        self.repo, self.campus, self.now, self.audit = repo, campus, now, audit
    def member(self, account: str, institution: str):
        membership = self.campus.active_member(institution, account)
        if membership is None:
            raise PermissionError('campus_active_membership_required')
        if not self.campus.is_institution_active(institution):
            raise PermissionError('campus_institution_not_active')
        # Only the current tenant's active member AND active institution grant visibility.
        return membership
    def staff(self, account: str, institution: str, permission):
        member = self.member(account, institution)
        if not may(member, permission):
            raise PermissionError('campus_services_administrator_required')
        return member
    def list_resources(self, account, institution):
        self.member(account, institution)
        return tuple(r for r in self.repo.resources(institution) if r.active)
    def maintenance_tickets(self, account, institution, resource_id=None):
        member = self.member(account, institution)
        if resource_id and not any(r.id == resource_id for r in self.repo.resources(institution)):
            raise ValueError('campus_resource_not_found')
        owner = None if may(member, P.ROOMS_MAINTENANCE_ALL) else account
        return self.repo.maintenance_tickets(institution, resource_id, reported_by=owner)
    def unassigned_academic_sessions(self, account, institution):
        self.staff(account, institution,P.ROOMS_ALLOCATE)
        return self.repo.unassigned_academic_sessions(institution, self.now())
    def teaching_allocations(self, account, institution):
        self.staff(account, institution,P.ROOMS_ALLOCATE)
        return self.repo.teaching_allocations(institution)
    def calendar_allocations(self, account, institution):
        self.staff(account, institution,P.ROOMS_ALLOCATE)
        return self.repo.academic_allocations(institution)
    def list_bookings(self, account, institution, *, resource_id=None):
        member = self.member(account, institution)
        # Apply row-level visibility in SQL BEFORE pagination. A student must
        # never lose their own bookings because other users filled the first page.
        owner = None if may(member, P.ROOMS_BOOKINGS_ALL) else account
        return self.repo.bookings(institution, resource_id=resource_id, requested_by=owner)
