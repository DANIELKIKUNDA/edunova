"""Campus services rules on requests whose target is mutated by the repository."""
from datetime import timedelta
from ipaddress import ip_address
from urllib.parse import urlsplit


def _is_positive_integer(value) -> bool:
    return type(value) is int and value >= 1


# Physical resources -----------------------------------------------------------

def ensure_maintenance_transition_request(expected_version, action, note) -> None:
    """Closing a ticket (resolve or dismiss) requires a written resolution."""
    if not isinstance(expected_version, int) or isinstance(expected_version, bool) or expected_version < 1:
        raise ValueError('campus_maintenance_version_invalid')
    if action not in {'start', 'resolve', 'dismiss'}:
        raise ValueError('campus_maintenance_action_invalid')
    if not isinstance(note, str) or len(note.strip()) > 500 or (
            action in {'resolve', 'dismiss'} and len(note.strip()) < 8):
        raise ValueError('campus_maintenance_resolution_invalid')


def ensure_resource_version(expected_version) -> None:
    if not isinstance(expected_version, int) or expected_version < 1:
        raise ValueError('campus_resource_version_invalid')


def ensure_teaching_assignment_version(expected_version) -> None:
    if not _is_positive_integer(expected_version):
        raise ValueError('campus_teaching_version_invalid')


def ensure_academic_allocation_version(expected_version) -> None:
    if not _is_positive_integer(expected_version):
        raise ValueError('campus_academic_version_invalid')


_ACADEMIC_RESOURCE_KINDS = frozenset({'room', 'laboratory', 'library_space'})
ACADEMIC_EVENT_KINDS = ('session', 'exam', 'event')


def ensure_resource_active(resource) -> None:
    if resource is None or not resource.active:
        raise ValueError('campus_resource_unavailable')


def ensure_resource_in_service(resource) -> None:
    """Only an active, available resource accepts tickets, bookings and allocations."""
    if resource is None or not resource.active or resource.service_state != 'available':
        raise ValueError('campus_resource_unavailable')


def ensure_no_open_maintenance(has_open_ticket: bool) -> None:
    if has_open_ticket:
        raise ValueError('campus_maintenance_open_conflict')


def ensure_resource_can_be_deactivated(service_state, has_open_ticket) -> None:
    """`has_open_ticket` is only asked when the resource is otherwise available."""
    if service_state != 'available' or has_open_ticket():
        raise ValueError('campus_maintenance_open_conflict')


def ensure_maintenance_can_start(has_upcoming_academic_event, has_upcoming_teaching) -> None:
    """The questions are asked lazily, in this order."""
    if has_upcoming_academic_event():
        raise ValueError('campus_maintenance_academic_conflict')
    if has_upcoming_teaching():
        raise ValueError('campus_maintenance_teaching_conflict')


def service_state_after_maintenance(action: str, service_state: str) -> str:
    if action == 'start':
        if service_state != 'available':
            raise ValueError('campus_resource_unavailable')
        return 'maintenance'
    if action == 'resolve':
        if service_state != 'maintenance':
            raise ValueError('campus_maintenance_concurrent_conflict')
        return 'available'
    if service_state != 'available':
        raise ValueError('campus_maintenance_concurrent_conflict')
    return service_state


def ensure_slot_is_free(has_booking, has_academic_event, has_teaching) -> None:
    """One resource, one activity at a time. The questions are asked lazily, in this order."""
    if has_booking():
        raise ValueError('campus_resource_booking_conflict')
    if has_academic_event():
        raise ValueError('campus_resource_academic_conflict')
    if has_teaching():
        raise ValueError('campus_resource_teaching_conflict')


def ensure_resource_hosts_academic_activity(kind: str) -> None:
    if kind not in _ACADEMIC_RESOURCE_KINDS:
        raise ValueError('campus_academic_resource_kind_invalid')


def ensure_calendar_event_allocatable(event) -> None:
    if event is None or event.state != 'scheduled' or event.kind not in ACADEMIC_EVENT_KINDS:
        raise ValueError('campus_academic_event_not_eligible')
    if event.kind in ('session', 'exam') and not event.offering_id:
        raise ValueError('campus_academic_offering_required')


def ensure_calendar_event_unassigned(already_assigned: bool) -> None:
    if already_assigned:
        raise ValueError('campus_academic_event_already_assigned')


def ensure_teaching_session_allocatable(session) -> None:
    if session is None or session.state != 'planned':
        raise ValueError('campus_teaching_session_not_eligible')


def ensure_teaching_session_unassigned(already_assigned: bool) -> None:
    if already_assigned:
        raise ValueError('campus_teaching_session_already_assigned')


# Events -----------------------------------------------------------------------

def is_event_kind(kind) -> bool:
    """Only calendar entries of kind event take registrations, not classes or exams."""
    return kind == 'event'


def is_cancelled_event(state) -> bool:
    return state == 'cancelled'


def _accepts_registrations(kind, state, starts_at, now) -> bool:
    return is_event_kind(kind) and state == 'scheduled' and starts_at > now


def event_registration_is_open(kind, state, starts_at, capacity, registered, now) -> bool:
    return (_accepts_registrations(kind, state, starts_at, now) and capacity > 0
            and registered < capacity)


def ensure_event_capacity_configurable(kind, state, starts_at, now) -> None:
    if not _accepts_registrations(kind, state, starts_at, now):
        raise ValueError('campus_event_registration_unavailable')


def ensure_event_open_to_registration(kind, state, starts_at, capacity, now) -> None:
    if not _accepts_registrations(kind, state, starts_at, now) or capacity <= 0:
        raise ValueError('campus_event_registration_unavailable')


def ensure_capacity_covers_registrations(capacity: int, registered: int) -> None:
    if capacity < registered:
        raise ValueError('campus_event_capacity_conflict')


def ensure_not_already_registered(registration_state: str | None) -> None:
    if registration_state == 'registered':
        raise ValueError('campus_event_already_registered')


def ensure_seat_left(registered: int, capacity: int) -> None:
    if registered >= capacity:
        raise ValueError('campus_event_capacity_conflict')


def event_raises_alerts(kind, state) -> bool:
    """A registrant is told about upcoming and cancelled events only."""
    return is_event_kind(kind) and state in ('scheduled', 'cancelled')



def ensure_event_version(expected_version) -> None:
    if not _is_positive_integer(expected_version):
        raise ValueError('campus_event_version_invalid')


def ensure_event_capacity(capacity) -> None:
    if type(capacity) is not int or not 0 <= capacity <= 5000:
        raise ValueError('campus_event_capacity_invalid')


# Physical library -------------------------------------------------------------

def ensure_library_policy_within_bounds(loan_days, max_open_loans, max_renewals, renewal_days) -> None:
    for value, lo, hi in ((loan_days, 1, 60), (max_open_loans, 1, 10),
                          (max_renewals, 0, 2), (renewal_days, 1, 30)):
        if type(value) is not int or not lo <= value <= hi:
            raise ValueError('campus_library_policy_invalid')


def ensure_library_policy_version(expected_version) -> None:
    """Version 0 designates the default policy that has no stored row yet."""
    if type(expected_version) is not int or expected_version < 0:
        raise ValueError('campus_library_version_invalid')


def ensure_library_item_version(expected_version) -> None:
    if not _is_positive_integer(expected_version):
        raise ValueError('campus_library_version_invalid')


def ensure_loan_incident_condition(condition) -> None:
    if condition not in ('lost', 'damaged'):
        raise ValueError('campus_library_incident_invalid')


# Alumni -----------------------------------------------------------------------

def alumni_profile(display_name, program_name, graduation_year, headline, visible,
                   expected_version, current_year) -> dict:
    """The normalised profile of an alumni application, or the reason to refuse it."""
    if any(not isinstance(v, str) for v in (display_name, program_name, headline)):
        raise ValueError('alumni_profile_fields_invalid')
    display_name, program_name, headline = display_name.strip(), program_name.strip(), headline.strip()
    if not (2 <= len(display_name) <= 160 and 2 <= len(program_name) <= 160 and len(headline) <= 240):
        raise ValueError('alumni_profile_fields_invalid')
    if type(graduation_year) is not int or not 1950 <= graduation_year <= current_year:
        raise ValueError('alumni_graduation_year_invalid')
    if type(visible) is not bool or type(expected_version) is not int or expected_version < 0:
        raise ValueError('alumni_profile_version_invalid')
    return dict(display_name=display_name, program_name=program_name,
                graduation_year=graduation_year, headline=headline, visible=visible)


def alumni_decision_reference(decision, reference, expected_version) -> str:
    """A verification or rejection must cite a reference."""
    if decision not in ('verified', 'rejected'):
        raise ValueError('alumni_decision_invalid')
    if not isinstance(reference, str) or not 6 <= len(reference.strip()) <= 160:
        raise ValueError('alumni_reference_required')
    if not _is_positive_integer(expected_version):
        raise ValueError('alumni_profile_version_invalid')
    return reference.strip()


def alumni_submission_state() -> dict:
    """Every submission, first or revised, goes back to unverified."""
    return dict(status='pending', verification_reference='', reviewed_by=None)


def ensure_not_self_verification(profile_account_id, actor_id) -> None:
    if profile_account_id == actor_id:
        raise PermissionError('alumni_self_verification_forbidden')


def alumni_visibility_after_decision(visible: bool, decision: str) -> bool:
    """Only a verified profile may stay visible."""
    return visible and is_verified_alumni(decision)


def alumni_opportunity(title, description, application_url) -> tuple[str, str, str]:
    if not isinstance(title, str) or not isinstance(description, str) or not isinstance(application_url, str):
        raise ValueError('alumni_opportunity_fields_invalid')
    title, description, application_url = title.strip(), description.strip(), application_url.strip()
    if not (4 <= len(title) <= 180 and 10 <= len(description) <= 2000 and len(application_url) <= 500):
        raise ValueError('alumni_opportunity_fields_invalid')
    if application_url:
        _ensure_publishable_url(application_url)
    return title, description, application_url


def _ensure_publishable_url(application_url: str) -> None:
    # Published URLs are shown to students/alumni. Refuse ambiguous or
    # local targets (including IP literals), embedded credentials and
    # control characters rather than trusting urlsplit's permissive parse.
    try:
        url = urlsplit(application_url)
        hostname = url.hostname
        port = url.port  # Forces validation of malformed port numbers.
        if (url.scheme != 'https' or not hostname or url.username is not None
                or url.password is not None or url.fragment
                or any(c.isspace() or ord(c) < 32 or ord(c) == 127
                       for c in application_url)
                or hostname.rstrip('.').lower() in {'localhost'}
                or hostname.lower().endswith(('.localhost', '.local', '.internal'))
                or '.' not in hostname.rstrip('.')
                or port == 0):
            raise ValueError('alumni_opportunity_url_invalid')
        try:
            ip_address(hostname)
        except ValueError:
            pass  # Public DNS name; no network lookup is performed.
        else:
            raise ValueError('alumni_opportunity_url_invalid')
    except (ValueError, TypeError):
        raise ValueError('alumni_opportunity_url_invalid') from None


def ensure_alumni_opportunity_version(expected_version) -> None:
    if not _is_positive_integer(expected_version):
        raise ValueError('alumni_opportunity_version_invalid')


# Who may act ------------------------------------------------------------------

ADMINISTRATOR_ROLES = frozenset({'owner', 'rector', 'admin', 'academic_admin'})
# Administrators and auditors see every request and loan, others only their own.
OVERSIGHT_ROLES = ADMINISTRATOR_ROLES | {'auditor'}


def can_administer(role) -> bool:
    return role in ADMINISTRATOR_ROLES


def sees_all_records(role) -> bool:
    return role in OVERSIGHT_ROLES


def is_read_only(role) -> bool:
    """Auditors consult, they never request, borrow or register."""
    return role == 'auditor'


def holds_active_membership(membership_status) -> bool:
    return membership_status == 'active'


def is_verified_alumni(profile_status) -> bool:
    return profile_status == 'verified'


def alumni_access_is_revoked(membership_status) -> bool:
    """An explicit revocation or suspension takes precedence over alumni status."""
    return membership_status in ('revoked', 'suspended')


# Alerts -----------------------------------------------------------------------

LOAN_DUE_WARNING = timedelta(days=3)
CANCELLATION_ALERT_PERIOD = timedelta(days=7)
EVENT_SOON_WINDOW = timedelta(hours=24)
ALERT_LEVEL_RANK = {'urgent': 0, 'warning': 1, 'info': 2}
ALERT_FEED_SIZE = 50


def is_overdue_alert(kind) -> bool:
    return kind == 'library_overdue'


def is_due_soon_alert(kind) -> bool:
    return kind == 'library_due'


def loan_alert_kind(due_at, now) -> str | None:
    if due_at <= now:
        return 'library_overdue'
    if due_at <= now + LOAN_DUE_WARNING:
        return 'library_due'
    return None


def booking_cancellation_is_recent(ends_at, changed_at, now) -> bool:
    return now - CANCELLATION_ALERT_PERIOD <= ends_at and changed_at <= now


def cancelled_event_is_recent(ends_at, now) -> bool:
    return ends_at >= now - CANCELLATION_ALERT_PERIOD


def event_is_soon(starts_at, now) -> bool:
    return now < starts_at <= now + EVENT_SOON_WINDOW


def prioritised_alerts(alerts: list[dict]) -> list[dict]:
    """Most urgent first, then oldest; a finite, stable feed even with a very large history."""
    ordered = sorted(alerts, key=lambda item: (ALERT_LEVEL_RANK[item['level']], item['occurs_at'], item['id']))
    return ordered[:ALERT_FEED_SIZE]
