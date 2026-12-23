from app.modules.campus.application.contracts import MemberRole

FINANCE_WRITE = {MemberRole.OWNER, MemberRole.RECTOR, MemberRole.ADMIN}
FINANCE_READ = FINANCE_WRITE | {MemberRole.ACADEMIC_ADMIN, MemberRole.AUDITOR}


def student_of(student_repo, institution_id, student_id):
    student = student_repo.get(student_id)
    if not student or student.institution_id != institution_id:
        raise ValueError("finance_student_not_found")
    return student
