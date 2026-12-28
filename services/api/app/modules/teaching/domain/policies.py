"""Who administers teaching, and the limits of course material."""

ADMINISTRATOR_ROLES = frozenset({'owner', 'rector', 'admin', 'academic_admin', 'faculty_admin'})
COURSE_FILE_MAX_BYTES = 25 * 1024 * 1024


def can_administer(role) -> bool:
    """A faculty administrator is further limited to the units they manage."""
    return role in ADMINISTRATOR_ROLES


def completion_percent(taught_topics: int, planned_topics: int) -> int:
    return round(taught_topics * 100 / planned_topics) if planned_topics else 0


def is_limited_to_own_units(role) -> bool:
    return role == 'faculty_admin'


def is_student(role) -> bool:
    return role == 'student'


def is_teacher(role) -> bool:
    return role == 'teacher'


def can_approve_syllabus(role, assignment) -> bool:
    """An administrator, or the course's lead teacher while their assignment is active."""
    if can_administer(role):
        return True
    return bool(is_teacher(role) and assignment and assignment.active and assignment.is_lead)

def ensure_faculty_teacher_scope(role, teacher, allowed):
    if is_limited_to_own_units(role) and teacher.unit_id not in allowed():
        raise PermissionError('teaching_teacher_scope_forbidden')
