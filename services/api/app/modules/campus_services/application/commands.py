"""Write side of campus_services: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional
"""Business rules for university physical-resource reservations.

Physical rooms and lab/equipment reservations complement existing campus
calendar and teaching timetable; they do not replace those modules.
"""
import uuid
from app.modules.campus.application.contracts import MemberRole
from app.modules.campus_services.application.ports import CampusAccess
from app.modules.campus_services.domain.model import CampusResource, CampusBooking, MaintenanceTicket
from app.modules.campus_services.domain.policies import (ensure_academic_allocation_version, ensure_maintenance_transition_request,
    ensure_resource_version, ensure_teaching_assignment_version)

_STAFF = frozenset({MemberRole.OWNER, MemberRole.RECTOR, MemberRole.ADMIN, MemberRole.ACADEMIC_ADMIN})
_VIEW_STAFF = _STAFF | {MemberRole.FACULTY_ADMIN, MemberRole.AUDITOR}


class CampusServicesCommands:
    def __init__(self, queries, unit_of_work, repo, campus: CampusAccess, now, audit=None):
        self.queries = queries
        self.unit_of_work = unit_of_work
        self.repo, self.campus, self.now, self.audit = repo, campus, now, audit
    def _audit(self, account, action, target, id):
        if self.audit:
            self.audit.write(actor_id=account, action=action,
                             entity_type=target, entity_id=id, metadata={})
    @transactional
    def register_resource(self, account, institution, *, kind, code, name, location='', capacity=1):
        self.queries.staff(account, institution)
        resource = CampusResource.register('res_' + uuid.uuid4().hex, institution, kind=kind,
                                           code=code, name=name, location=location,
                                           capacity=capacity, now=self.now())
        self.repo.add_resource(resource)
        self._audit(account, 'campus.resource.created', 'campus_resource', resource.id)
        return resource
    @transactional
    def report_maintenance(self, account, institution, resource_id, description):
        member = self.queries.member(account, institution)
        if member.role == MemberRole.AUDITOR:
            raise PermissionError('campus_services_auditor_read_only')
        ticket = MaintenanceTicket.report('mnt_' + uuid.uuid4().hex, institution,
                                          resource_id=resource_id, reported_by=account,
                                          description=description, now=self.now())
        result = self.repo.report_maintenance(ticket)
        self._audit(account, 'campus.maintenance.reported', 'campus_maintenance', result.id)
        return result
    @transactional
    def transition_maintenance(self, account, institution, ticket_id, expected_version, action, note=''):
        self.queries.staff(account, institution)
        ensure_maintenance_transition_request(expected_version, action, note)
        result = self.repo.transition_maintenance(
            institution, ticket_id, expected_version, action, note.strip(), self.now())
        self._audit(account, 'campus.maintenance.' + action, 'campus_maintenance', result.id)
        return result
    @transactional
    def deactivate_resource(self, account, institution, resource_id, expected_version):
        self.queries.staff(account, institution)
        ensure_resource_version(expected_version)
        resource = self.repo.deactivate_resource(institution, resource_id, expected_version, self.now())
        self._audit(account, 'campus.resource.deactivated', 'campus_resource', resource.id)
        return resource
    @transactional
    def book(self, account, institution, *, resource_id, purpose, starts_at, ends_at):
        member = self.queries.member(account, institution)
        # Auditors are strictly read-only. Other active campus members can request a resource.
        if member.role == MemberRole.AUDITOR:
            raise PermissionError('campus_services_auditor_read_only')
        booking = CampusBooking.request('bkg_' + uuid.uuid4().hex, institution,
                                        resource_id=resource_id, requested_by=account,
                                        purpose=purpose, starts_at=starts_at, ends_at=ends_at,
                                        now=self.now())
        # Repository locks parent resource and checks overlap inside ONE transaction.
        self.repo.add_booking(booking)
        self._audit(account, 'campus.booking.created', 'campus_booking', booking.id)
        return booking
    @transactional
    def assign_teaching_room(self, account, institution, teaching_session_id, resource_id):
        self.queries.staff(account, institution)
        result = self.repo.assign_teaching_room(institution, teaching_session_id,
                                                 resource_id, account, self.now())
        self._audit(account, 'campus.teaching_room.assigned', 'campus_teaching_room', result['id'])
        return result
    @transactional
    def release_teaching_room(self, account, institution, assignment_id, expected_version):
        self.queries.staff(account, institution)
        ensure_teaching_assignment_version(expected_version)
        result = self.repo.release_teaching_room(institution, assignment_id, expected_version)
        self._audit(account, 'campus.teaching_room.released', 'campus_teaching_room', assignment_id)
        return result
    @transactional
    def assign_calendar_resource(self, account, institution, event_id, resource_id):
        self.queries.staff(account, institution)
        result = self.repo.assign_calendar_resource(institution, event_id, resource_id,
                                                   account, self.now())
        self._audit(account, 'campus.academic_resource.assigned', 'campus_academic_allocation', result['id'])
        return result
    @transactional
    def release_calendar_resource(self, account, institution, allocation_id, expected_version):
        self.queries.staff(account, institution)
        ensure_academic_allocation_version(expected_version)
        result = self.repo.release_calendar_resource(institution, allocation_id, expected_version)
        self._audit(account, 'campus.academic_resource.released', 'campus_academic_allocation', allocation_id)
        return result
    @transactional
    def cancel_booking(self, account, institution, booking_id, expected_version):
        member = self.queries.member(account, institution)
        current = self.repo.booking(institution, booking_id)
        if current is None:
            raise ValueError('campus_booking_not_found')
        if current.requested_by != account and member.role not in _STAFF:
            raise PermissionError('campus_booking_owner_required')
        if member.role == MemberRole.AUDITOR:
            raise PermissionError('campus_services_auditor_read_only')
        booking = self.repo.cancel_booking(institution, booking_id, expected_version, self.now())
        self._audit(account, 'campus.booking.cancelled', 'campus_booking', booking.id)
        return booking
