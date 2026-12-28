from app.modules.student_finance.domain.policies import FINANCE_READ_ROLES as FINANCE_READ
from app.modules.student_finance.domain.policies import FINANCE_WRITE_ROLES as FINANCE_WRITE


def student_of(student_repo, institution_id, student_id):
    student = student_repo.get(student_id)
    if not student or student.institution_id != institution_id:
        raise ValueError("finance_student_not_found")
    return student

from app.modules.student_finance.domain.policies import CASH_WRITE_ROLES as CASH_WRITE
