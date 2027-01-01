"""Rules of the student records that span several objects."""
from app.modules.student_records.domain.model import RegistrationState

CLOSED_REGISTRATIONS = {RegistrationState.COMPLETED, RegistrationState.WITHDRAWN}


def ensure_admitted(applicant):
    if not applicant:
        raise ValueError('student_admitted_review_required')


def ensure_cohort_fits_campaign(applicant, cohort):
    """The first cohort is active and matches the admitted programme and year."""
    if not applicant.program_unit_id or not cohort or not cohort.active:
        raise ValueError('student_valid_campaign_cohort_required')
    if (cohort.program_unit_id != applicant.program_unit_id
            or cohort.academic_period_id != applicant.academic_year_id):
        raise ValueError('student_cohort_campaign_mismatch')


def ensure_cohort_follows_admitted_curriculum(cohort_curriculum_id, applicant):
    if cohort_curriculum_id != applicant.curriculum_id:
        raise ValueError('student_cohort_curriculum_mismatch')


def ensure_no_existing_record(existing):
    if existing:
        raise ValueError('student_record_already_exists')


def ensure_active_record(student, institution_id):
    if not student or student.institution_id != institution_id or student.state != 'active':
        raise ValueError('student_active_record_required')


def ensure_compatible_cohort(cohort, student):
    if not cohort or not cohort.active or cohort.program_unit_id != student.program_unit_id:
        raise ValueError('student_compatible_cohort_required')


def ensure_cohort_has_curriculum(curriculum_id):
    if not curriculum_id:
        raise ValueError('student_cohort_curriculum_required')


def ensure_previous_registration_closed(registrations):
    if registrations and registrations[-1].state not in CLOSED_REGISTRATIONS:
        raise ValueError('student_previous_registration_must_be_closed')


def ensure_academic_year_progresses(previous_year, next_year):
    if previous_year and next_year and next_year.starts_on <= previous_year.starts_on:
        raise ValueError('student_academic_year_must_progress')


def ensure_administrative_reason(reason):
    if not reason or len(reason.strip()) < 3:
        raise ValueError('student_administrative_reason_required')


def ensure_may(allowed):
    if not allowed:
        raise PermissionError('campus_role_forbidden')


def ensure_dossier_access(may_open, actor_id, student_account_id):
    """Full identity/administrative history is not the academic directory."""
    if not may_open and actor_id != student_account_id:
        raise PermissionError('student_record_forbidden')


def ensure_may_list(units):
    """`units` is None without any limit, and empty when nothing may be read."""
    if units is not None and not units:
        raise PermissionError('student_record_forbidden')


def ensure_member(member):
    if not member:
        raise PermissionError('campus_membership_required')


def ensure_record_found(student):
    if not student:
        raise ValueError('student_record_not_found')


def ensure_someone_waits(issued):
    """Everyone already uses their account: no code is left to hand over."""
    if not issued:
        raise ValueError('student_access_nobody_waiting')
