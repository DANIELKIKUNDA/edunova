"""Read side of academic delivery: never writes."""
from app.modules.campus.application.contracts import MemberRole
from app.modules.academic_delivery.application.ports import CampusAccess
from app.modules.academic_delivery.domain.policies import ensure_offering_bound
from app.modules.student_records.application.contracts import RegistrationState, CourseRegistrationState, StudentState
ADMIN={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN,MemberRole.ACADEMIC_ADMIN,MemberRole.FACULTY_ADMIN}


class AcademicDeliveryQueries:
    def __init__(self,repo,campus:CampusAccess,teaching,academic,students,now,audit=None):
        self.repo=repo;self.campus=campus;self.teaching=teaching;self.academic=academic;self.students=students;self.now=now;self.audit=audit
    def assert_student_eligible(self,account_id,i,offering_id):
        link=self.repo.link_for_offering(i,offering_id)
        ensure_offering_bound(link)
        student=self.students.by_account(i,account_id)
        if not student or student.state!=StudentState.ACTIVE:raise PermissionError('academic_delivery_active_student_required')
        if student.cohort_id!=link.cohort_id or student.curriculum_id!=link.curriculum_id:raise PermissionError('academic_delivery_student_scope_mismatch')
        regs=[r for r in self.students.registrations(student.id) if r.cohort_id==link.cohort_id and r.curriculum_id==link.curriculum_id and r.state==RegistrationState.ENROLLED]
        if not regs:raise PermissionError('academic_delivery_active_registration_required')
        cr=self.repo.course_registration(student.id,link.curriculum_course_id)
        if not cr or cr.registration_id not in {r.id for r in regs}:raise PermissionError('academic_delivery_course_registration_required')
        if cr.state not in {CourseRegistrationState.ENROLLED,CourseRegistrationState.FAILED}:raise PermissionError('academic_delivery_course_not_active')
        return cr
