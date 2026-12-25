"""Read side of campus_services: never writes."""
from __future__ import annotations
import uuid
from app.modules.campus_services.application.queries import CampusServicesQueries
from app.modules.campus_services.domain.policies import is_event_kind


class CampusEventRegistrationQueries:
    def __init__(self, repo, campus_services: CampusServicesQueries, calendar, now, audit=None):
        self.repo, self.services, self.calendar, self.now, self.audit = (
            repo, campus_services, calendar, now, audit)
    def member(self, account, institution):
        return self.services.member(account, institution)
    def visible(self, account, institution, event_id):
        # Use the existing cohort visibility semantics from Campus Operations.
        for event in self.calendar.calendar(account, institution):
            if event.id == event_id:
                return event
        raise ValueError('campus_event_not_found')
    def list_events(self, account, institution):
        self.member(account, institution)
        events = self.calendar.calendar(account, institution)
        summaries = self.repo.summaries(institution, [event.id for event in events],
                                        account, self.now())
        return [{
            'id': event.id, 'title': event.title, 'details': event.details,
            'kind': event.kind.value, 'state': event.state.value,
            'starts_at': event.starts_at.isoformat(), 'ends_at': event.ends_at.isoformat(),
            'location': event.location, 'row_version': event.row_version,
            'cohort_id': event.cohort_id,
            **summaries.get(event.id, {})
        } for event in events if is_event_kind(event.kind.value)]
    def my_registrations(self, account, institution):
        self.member(account, institution)
        return self.repo.list_for_account(institution, account)
