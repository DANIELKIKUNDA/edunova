"""Rules binding a teaching offering to the curriculum followed by its cohort."""


def ensure_cohort_has_curriculum(binding):
    if not binding:
        raise ValueError('academic_delivery_cohort_curriculum_required')


def ensure_published_curriculum(curriculum):
    if not curriculum or curriculum.state != 'published':
        raise ValueError('academic_delivery_published_curriculum_required')


def ensure_course_of_cohort_curriculum(courses, curriculum_course_id):
    if not next((c for c in courses if c.id == curriculum_course_id), None):
        raise ValueError('academic_delivery_course_not_in_cohort_curriculum')


def ensure_offering_fits_curriculum(cohort, period, curriculum):
    if not cohort or not period:
        raise ValueError('academic_delivery_invalid_scope')
    if cohort.program_unit_id != curriculum.program_unit_id:
        raise ValueError('academic_delivery_program_mismatch')
    # Offering period must belong to the curriculum academic year, directly or through a semester/term parent.
    period_year = period.id if period.kind == 'academic_year' else period.parent_id
    if period_year != curriculum.effective_academic_year_id:
        raise ValueError('academic_delivery_academic_year_mismatch')


def ensure_binding_unchanged(existing_link, curriculum_course_id):
    """An offering keeps the curriculum course it was first bound to."""
    if existing_link and existing_link.curriculum_course_id != curriculum_course_id:
        raise ValueError('academic_delivery_offering_already_bound')


def ensure_result_final(*, complete, published):
    if not complete or not published:
        raise ValueError('academic_delivery_final_result_required')


def ensure_offering_bound(link):
    if not link:
        raise ValueError('academic_delivery_offering_unbound')


ADMINISTRATOR_ROLES = frozenset({'owner', 'rector', 'admin', 'academic_admin', 'faculty_admin'})
# A failed course is still attended and may be assessed again.
ASSESSABLE_REGISTRATION_STATES = frozenset({'enrolled', 'failed'})


def can_administer(role):
    return role in ADMINISTRATOR_ROLES


def ensure_course_is_active(registration_state):
    if registration_state not in ASSESSABLE_REGISTRATION_STATES:
        raise PermissionError('academic_delivery_course_not_active')


def is_active_student(student_state) -> bool:
    return student_state == 'active'


def is_current_registration(registration_state) -> bool:
    return registration_state == 'enrolled'

def ensure_faculty_scope(role, cohort, allowed_units):
    if role == 'faculty_admin' and (not cohort or cohort.program_unit_id not in allowed_units()):
        raise PermissionError('academic_delivery_faculty_scope_forbidden')


def is_student(role):
    return role == 'student'
