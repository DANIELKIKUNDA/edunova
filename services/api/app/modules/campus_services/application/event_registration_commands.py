"""Write side of campus_services: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional
"""Opt-in university events, reusing the existing Campus Operations calendar.

No parallel calendar or autonomous invitation subsystem is introduced.
"""
import uuid
from app.modules.campus.application.contracts import MemberRole
from app.modules.campus_services.application.queries import CampusServicesQueries


class CampusEventRegistrationCommands:
    def __init__(self, queries, unit_of_work, repo, campus_services: CampusServicesQueries, calendar, now, audit=None):
        self.queries = queries
        self.unit_of_work = unit_of_work
        self.repo, self.services, self.calendar, self.now, self.audit = (
            repo, campus_services, calendar, now, audit)
    def _audit(self, account, action, event_id):
        if self.audit:
            self.audit.write(actor_id=account, action=action,
                             entity_type='campus_event', entity_id=event_id, metadata={})
    @transactional
    def configure(self, account, institution, event_id, expected_version, capacity):
        self.services.staff(account, institution)
        if type(expected_version) is not int or expected_version < 1:
            raise ValueError('campus_event_version_invalid')
        if type(capacity) is not int or not 0 <= capacity <= 5000:
            raise ValueError('campus_event_capacity_invalid')
        self.queries.visible(account, institution, event_id)
        result = self.repo.configure(institution, event_id, expected_version, capacity, self.now())
        self._audit(account, 'campus.event.capacity_updated', event_id)
        return result
    @transactional
    def register(self, account, institution, event_id):
        member = self.queries.member(account, institution)
        if member.role == MemberRole.AUDITOR:
            raise PermissionError('campus_event_auditor_read_only')
        self.queries.visible(account, institution, event_id)
        result = self.repo.join(institution, event_id, account, self.now(),
                                'evr_' + uuid.uuid4().hex)
        self._audit(account, 'campus.event.registered', event_id)
        return result
    @transactional
    def cancel(self, account, institution, event_id, expected_version):
        member = self.queries.member(account, institution)
        if member.role == MemberRole.AUDITOR:
            raise PermissionError('campus_event_auditor_read_only')
        if type(expected_version) is not int or expected_version < 1:
            raise ValueError('campus_event_version_invalid')
        # Do not require calendar visibility: someone leaving a cohort must still
        # be able to cancel their own existing registration, never another's.
        result = self.repo.cancel(institution, event_id, account, expected_version, self.now())
        self._audit(account, 'campus.event.registration_cancelled', event_id)
        return result
