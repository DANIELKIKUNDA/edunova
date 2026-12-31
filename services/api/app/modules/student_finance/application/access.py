from app.modules.access_control.application.contracts import Permission
from app.modules.access_control.application.ports import AccessRights
from app.modules.student_finance.domain.policies import ensure_finance_right

FINANCE_READ = Permission.FINANCE_VIEW
FINANCE_WRITE = Permission.FINANCE_MANAGE
FINANCE_ONLINE = Permission.FINANCE_ONLINE
CASH_WRITE = Permission.FINANCE_CASH


def require_right(campus, rights: AccessRights, institution_id, account_id, permission):
    campus.membership(account_id, institution_id)
    held = rights.rights_of(institution_id, account_id)
    ensure_finance_right(held.allows(permission))
    return held


def student_of(student_repo, institution_id, student_id):
    student = student_repo.get(student_id)
    if not student or student.institution_id != institution_id:
        raise ValueError("finance_student_not_found")
    return student
