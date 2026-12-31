"""Who may act in campus operations, and how campus notices are delivered."""
from datetime import timedelta

CAMPUS_NOTICE_LIFETIME = timedelta(days=7)
CAMPUS_NOTICE_PRIORITY = 85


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

def ensure_calendar_scope(offering_id, cohort_id, offering, cohort_exists):
    if offering_id:
        if not offering:
            raise ValueError('calendar_offering_not_found')
        if cohort_id and cohort_id != offering.cohort_id:
            raise ValueError('calendar_offering_cohort_mismatch')
        return offering.cohort_id
    if cohort_id and not cohort_exists():
        raise ValueError('calendar_cohort_not_found')
    return cohort_id
