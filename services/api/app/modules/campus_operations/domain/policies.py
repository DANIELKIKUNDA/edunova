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


def is_student(role) -> bool:
    return role == 'student'


def is_teacher(role) -> bool:
    return role == 'teacher'


def audience_admits(audience, role) -> bool:
    """A feed hides notices for students or for teachers from everyone else."""
    if audience == 'students' and not is_student(role):
        return False
    return not (audience == 'teachers' and not is_teacher(role))


def institution_audience_includes(audience, role) -> bool:
    """Who is notified of a notice that is not attached to a course."""
    return (audience == 'institution' or audience == 'students' and is_student(role)
            or audience == 'teachers' and is_teacher(role))


def teaches_course(role, assignment) -> bool:
    """A withdrawn teaching assignment grants nothing."""
    return bool(is_teacher(role) and assignment and assignment.active)

def can_read_absence_requests(role):
    return can_administer(role) or is_teacher(role) or is_student(role)


def ensure_calendar_scope(role, offering_id, cohort_id, offering, cohort_exists):
    """A teacher may post only to their own course, never institution-wide."""
    if is_teacher(role) and not offering_id:
        raise PermissionError('calendar_teacher_offering_required')
    if offering_id:
        if not offering:
            raise ValueError('calendar_offering_not_found')
        if cohort_id and cohort_id != offering.cohort_id:
            raise ValueError('calendar_offering_cohort_mismatch')
        return offering.cohort_id
    if cohort_id and not cohort_exists():
        raise ValueError('calendar_cohort_not_found')
    return cohort_id
