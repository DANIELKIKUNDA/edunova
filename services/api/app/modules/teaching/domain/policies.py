"""Who administers teaching, and the limits of course material."""

COURSE_FILE_MAX_BYTES = 25 * 1024 * 1024


def completion_percent(taught_topics: int, planned_topics: int) -> int:
    return round(taught_topics * 100 / planned_topics) if planned_topics else 0


def is_student(role) -> bool:
    return role == 'student'


def is_teacher(role) -> bool:
    return role == 'teacher'


def leads_course(role, assignment) -> bool:
    """The course's lead teacher, while their assignment is active."""
    return bool(is_teacher(role) and assignment and assignment.active and assignment.is_lead)


def ensure_teacher_in_reach(teacher, units):
    """Whoever staffs only some units picks teachers from these units (`units` is None without limit)."""
    if units is not None and teacher.unit_id not in units:
        raise PermissionError('teaching_teacher_scope_forbidden')
