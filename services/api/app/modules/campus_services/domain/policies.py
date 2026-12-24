"""Campus services rules on requests whose target is mutated by the repository."""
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


# Events -----------------------------------------------------------------------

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
