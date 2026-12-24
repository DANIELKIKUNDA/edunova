"""Who administers teaching, and the limits of course material."""

ADMINISTRATOR_ROLES = frozenset({'owner', 'rector', 'admin', 'academic_admin', 'faculty_admin'})
COURSE_FILE_MAX_BYTES = 25 * 1024 * 1024


def can_administer(role) -> bool:
    """A faculty administrator is further limited to the units they manage."""
    return role in ADMINISTRATOR_ROLES


def completion_percent(taught_topics: int, planned_topics: int) -> int:
    return round(taught_topics * 100 / planned_topics) if planned_topics else 0
