from app.modules.student_records.domain.model import RegistrationState, StudentState

STUDENT_TRANSITIONS = {
    StudentState.ACTIVE: {StudentState.SUSPENDED, StudentState.WITHDRAWN, StudentState.GRADUATED},
    StudentState.SUSPENDED: {StudentState.ACTIVE, StudentState.WITHDRAWN},
    StudentState.WITHDRAWN: {StudentState.ARCHIVED},
    StudentState.GRADUATED: {StudentState.ARCHIVED},
    StudentState.ARCHIVED: set(),
}
REGISTRATION_TRANSITIONS = {
    RegistrationState.ENROLLED: {RegistrationState.SUSPENDED, RegistrationState.WITHDRAWN,
                                 RegistrationState.COMPLETED, RegistrationState.CANCELLED},
    RegistrationState.SUSPENDED: {RegistrationState.ENROLLED, RegistrationState.WITHDRAWN,
                                  RegistrationState.CANCELLED},
    RegistrationState.WITHDRAWN: set(),
    RegistrationState.COMPLETED: set(),
    RegistrationState.CANCELLED: set(),
}
CLOSED_REGISTRATIONS = {RegistrationState.COMPLETED, RegistrationState.WITHDRAWN}
