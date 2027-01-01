def ensure_member(member):
    if not member:
        raise PermissionError('resit_membership_required')


def ensure_allowed(allowed):
    if not allowed:
        raise PermissionError('resit_right_required')


def found(thing):
    if not thing:
        raise ValueError('resit_not_found')
    return thing


def is_teacher(role):
    return role == 'teacher'


def is_student(role):
    return role == 'student'


def ensure_student(member):
    if not member or not is_student(member.role):
        raise PermissionError('resit_student_required')


def awaited_registrations(rows, sitting):
    """Courses a student must still have marked before a jury of that sitting; rows are (session, course, entry)."""
    return frozenset(e.course_registration_id for s, c, e in rows if s.sitting <= sitting and not c.is_published)


def latest_sitting(sessions, semesters):
    return max((s.sitting for s in sessions if s.covers(semesters)), default=1)
