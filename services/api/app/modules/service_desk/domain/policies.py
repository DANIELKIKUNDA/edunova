"""Service desk rules that concern other people or the queue."""


def ensure_valid_assignee(member, staff_roles):
    """A request can only be handed to an active staff member."""
    if not member or member.role not in staff_roles:
        raise ValueError('service_request_assignee_invalid')


def ensure_valid_queue_page(limit, offset):
    if not 1 <= limit <= 200 or offset < 0:
        raise ValueError('service_request_pagination_invalid')


STAFF_ROLES = frozenset({'owner', 'rector', 'admin', 'academic_admin', 'faculty_admin'})


def is_staff(role) -> bool:
    return role in STAFF_ROLES
