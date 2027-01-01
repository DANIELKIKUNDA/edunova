"""Read side of academic delivery: never writes."""
from app.modules.access_control.application.contracts import Permission as P, may, may_somewhere
from app.modules.academic_delivery.application.ports import CampusAccess
from app.modules.academic_delivery.domain.policies import (is_student, is_dispensed, ensure_course_is_active, ensure_offering_bound,
    is_active_student, is_current_registration, ensure_cohort_in_reach, ensure_cohort_has_curriculum, ensure_published_curriculum, ensure_offering_fits_curriculum)

class AcademicDeliveryQueries:
    def __init__(self,repo,campus:CampusAccess,teaching,academic,students,now,audit=None):
        self.repo=repo;self.campus=campus;self.teaching=teaching;self.academic=academic;self.students=students;self.now=now;self.audit=audit
    def assert_student_eligible(self,account_id,i,offering_id):
        link=self.repo.link_for_offering(i,offering_id)
        ensure_offering_bound(link)
        student=self.students.by_account(i,account_id)
        if not student or not is_active_student(student.state):raise PermissionError('academic_delivery_active_student_required')
        if student.cohort_id!=link.cohort_id or student.curriculum_id!=link.curriculum_id:raise PermissionError('academic_delivery_student_scope_mismatch')
        regs=[r for r in self.students.registrations(student.id) if r.cohort_id==link.cohort_id and r.curriculum_id==link.curriculum_id and is_current_registration(r.state)]
        if not regs:raise PermissionError('academic_delivery_active_registration_required')
        cr=self.repo.course_registration(student.id,link.curriculum_course_id)
        if not cr or cr.registration_id not in {r.id for r in regs}:raise PermissionError('academic_delivery_course_registration_required')
        ensure_course_is_active(cr.state)
        return cr

    def is_dispensed(self, account_id, institution_id, offering_id):
        link = self.repo.link_for_offering(institution_id, offering_id)
        student = self.students.by_account(institution_id, account_id) if link else None
        course = self.repo.course_registration(student.id, link.curriculum_course_id) if student else None
        return bool(course and is_dispensed(course.state))

    def assert_published_result_readable(self, account_id, institution_id, offering_id, gradebook_id):
        # Eligibility for NEW marks is intentionally different from reading
        # one's immutable published result after a course is validated.
        member=self.campus.active_member(institution_id,account_id)
        if not member or not is_student(member.role):
            raise PermissionError('academic_delivery_result_read_forbidden')
        student=self.students.by_account(institution_id,account_id)
        if not student:
            raise PermissionError('academic_delivery_result_read_forbidden')
        result=next((r for r in self.repo.attempts(institution_id,student.id)
                     if r.student_account_id==account_id and r.offering_id==offering_id
                     and r.gradebook_id==gradebook_id),None)
        if result is None:
            raise PermissionError('academic_delivery_result_not_published')
        return result

    def binding_options(self,a,i,offering_id):
        member=self.campus.active_member(i,a)
        if not member or not may_somewhere(member,P.COURSES_LINK):
            raise PermissionError('academic_delivery_admin_required')
        offering=self.teaching.offering(i,offering_id)
        if not offering:raise ValueError('academic_delivery_offering_not_found')
        cohort=self.campus.cohort(i,offering.cohort_id)
        ensure_cohort_in_reach(may(member,P.COURSES_LINK,cohort.program_unit_id if cohort else None))
        binding=self.academic.binding_for_cohort(i,offering.cohort_id)
        ensure_cohort_has_curriculum(binding)
        curriculum=self.academic.curriculum(i,binding.curriculum_id)
        ensure_published_curriculum(curriculum)
        ensure_offering_fits_curriculum(cohort,self.campus.period(i,offering.academic_period_id),curriculum)
        return {'curriculum_id':curriculum.id,
                'courses':[{'id':c.id,'code':c.code,'title':c.title,'semester':c.semester} for c in self.academic.courses(curriculum.id)],
                'bound':self.repo.link_for_offering(i,offering_id)}
