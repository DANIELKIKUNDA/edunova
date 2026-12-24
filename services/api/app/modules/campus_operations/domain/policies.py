"""Who may act in campus operations, and how campus notices are delivered."""
from datetime import timedelta

ADMINISTRATOR_ROLES = frozenset({'owner', 'rector', 'admin', 'academic_admin'})
# Announcements and calendar events are also published by teachers, for their own courses.
PUBLISHER_ROLES = ADMINISTRATOR_ROLES | {'teacher'}
DASHBOARD_ROLES = PUBLISHER_ROLES | {'faculty_admin'}

CAMPUS_NOTICE_LIFETIME = timedelta(days=7)
CAMPUS_NOTICE_PRIORITY = 85


def can_administer(role) -> bool:
    return role in ADMINISTRATOR_ROLES


def can_publish(role) -> bool:
    return role in PUBLISHER_ROLES


def can_view_operations_dashboard(role) -> bool:
    return role in DASHBOARD_ROLES
