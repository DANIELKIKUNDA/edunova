"""Phase 16: institutional physical resources, distinct from the digital library."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import StrEnum

class ResourceKind(StrEnum):
    ROOM = 'room'
    LABORATORY = 'laboratory'
    EQUIPMENT = 'equipment'
    LIBRARY_SPACE = 'library_space'

class BookingState(StrEnum):
    CONFIRMED = 'confirmed'
    CANCELLED = 'cancelled'

@dataclass(frozen=True, slots=True)
class CampusResource:
    id: str
    institution_id: str
    kind: ResourceKind
    code: str
    name: str
    location: str
    capacity: int
    active: bool
    row_version: int
    created_at: datetime
    updated_at: datetime
    service_state: str = 'available'

    @classmethod
    def register(cls, id, institution_id, *, kind, code, name, location, capacity, now):
        try:
            resource_kind = ResourceKind(kind)
        except ValueError:
            raise ValueError('campus_resource_kind_invalid') from None
        code, name, location = code.strip().upper(), name.strip(), location.strip()
        if not 1 <= len(code) <= 40 or not 1 <= len(name) <= 180 or len(location) > 240:
            raise ValueError('campus_resource_fields_invalid')
        if not isinstance(capacity, int) or isinstance(capacity, bool) or not 1 <= capacity <= 5000:
            raise ValueError('campus_resource_capacity_invalid')
        return cls(id, institution_id, resource_kind, code, name, location, capacity,
                   True, 1, now, now)

@dataclass(frozen=True, slots=True)
class CampusBooking:
    id: str
    institution_id: str
    resource_id: str
    requested_by: str
    purpose: str
    starts_at: datetime
    ends_at: datetime
    state: BookingState
    row_version: int
    created_at: datetime
    updated_at: datetime
    cancellation_reason: str = ''

    @classmethod
    def request(cls, id, institution_id, *, resource_id, requested_by, purpose,
                starts_at, ends_at, now):
        """A reservation is at most 8 hours long and starts within the next 90 days."""
        purpose = purpose.strip()
        if not 1 <= len(purpose) <= 240:
            raise ValueError('campus_booking_purpose_invalid')
        if (starts_at.tzinfo is None or ends_at.tzinfo is None or
                starts_at.utcoffset() is None or ends_at.utcoffset() is None):
            raise ValueError('campus_booking_timezone_required')
        if (starts_at < now or starts_at > now + timedelta(days=90) or
                ends_at <= starts_at or ends_at - starts_at > timedelta(hours=8)):
            raise ValueError('campus_booking_window_invalid')
        return cls(id, institution_id, resource_id, requested_by, purpose,
                   starts_at.astimezone(timezone.utc), ends_at.astimezone(timezone.utc),
                   BookingState.CONFIRMED, 1, now, now)


class MaintenanceState(StrEnum):
    REPORTED = 'reported'
    IN_PROGRESS = 'in_progress'
    RESOLVED = 'resolved'
    DISMISSED = 'dismissed'

@dataclass(frozen=True, slots=True)
class MaintenanceTicket:
    id: str
    institution_id: str
    resource_id: str
    reported_by: str
    description: str
    status: MaintenanceState
    resolution: str
    row_version: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def report(cls, id, institution_id, *, resource_id, reported_by, description, now):
        if not isinstance(description, str) or not 8 <= len(description.strip()) <= 500:
            raise ValueError('campus_maintenance_description_invalid')
        return cls(id, institution_id, resource_id, reported_by, description.strip(),
                   MaintenanceState.REPORTED, '', 1, now, now)


# action -> (status the ticket must have, status it takes)
MAINTENANCE_TRANSITIONS = {
    'start': (MaintenanceState.REPORTED, MaintenanceState.IN_PROGRESS),
    'resolve': (MaintenanceState.IN_PROGRESS, MaintenanceState.RESOLVED),
    'dismiss': (MaintenanceState.REPORTED, MaintenanceState.DISMISSED),
}
