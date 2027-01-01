"""Write side of academic delivery: each command is one transaction."""
from uuid import uuid4
from app.modules.access_control.application.contracts import Permission as P, may, may_somewhere
from app.modules.academic_delivery.domain.model import OfferingCurriculumLink, PublishedCourseResult
from app.modules.academic_delivery.domain.policies import (
    ensure_binding_unchanged, ensure_cohort_has_curriculum, ensure_course_of_cohort_curriculum,
    ensure_offering_fits_curriculum, ensure_published_curriculum, ensure_result_final, ensure_cohort_in_reach,
)
from app.modules.academic_delivery.application.ports import CampusAccess
from app.modules.student_records.application.contracts import CourseRegistrationState
from app.modules.academic_delivery.application.queries import AcademicDeliveryQueries
from app.shared.application.ports.unit_of_work import transactional


class AcademicDeliveryCommands:
    def __init__(self, queries: AcademicDeliveryQueries, unit_of_work, repo, campus: CampusAccess, teaching, academic, students, now, audit=None):
        self.queries = queries
        self.unit_of_work = unit_of_work
        self.repo=repo;self.campus=campus;self.teaching=teaching;self.academic=academic;self.students=students;self.now=now;self.audit=audit
    def _audit(self,a,action,target,id,meta=None):
        if self.audit:self.audit.record(actor_id=a,action=action,target_type=target,target_id=id,metadata=meta or {})
    def _member(self,a,i):
        m=self.campus.active_member(i,a)
        if not m:raise PermissionError('academic_delivery_membership_required')
        return m
    @transactional
    def bind_offering(self,a,i,offering_id,curriculum_course_id):
        m=self._member(a,i)
        if not may_somewhere(m,P.COURSES_LINK):raise PermissionError('academic_delivery_admin_required')
        off=self.teaching.offering(i,offering_id)
        if not off:raise ValueError('academic_delivery_offering_not_found')
        cohort=self.campus.cohort(i,off.cohort_id)
        ensure_cohort_in_reach(may(m,P.COURSES_LINK,cohort.program_unit_id if cohort else None))
        binding=self.academic.binding_for_cohort(i,off.cohort_id)
        ensure_cohort_has_curriculum(binding)
        curriculum=self.academic.curriculum(i,binding.curriculum_id)
        ensure_published_curriculum(curriculum)
        ensure_course_of_cohort_curriculum(self.academic.courses(curriculum.id),curriculum_course_id)
        period=self.campus.period(i,off.academic_period_id)
        ensure_offering_fits_curriculum(cohort,period,curriculum)
        old=self.repo.link_for_offering(i,offering_id)
        ensure_binding_unchanged(old,curriculum_course_id)
        if old:return old
        x=OfferingCurriculumLink(uuid4().hex,i,offering_id,curriculum.id,curriculum_course_id,off.cohort_id,a,self.now());self.repo.save_link(x)
        self._audit(a,'academic_delivery.offering.bound','teaching_offering',offering_id,{'curriculum_course_id':curriculum_course_id})
        return x
    @transactional
    def record_published_result(self,a,i,offering_id,student_account_id,*,passed,complete,published,gradebook_id=None,percent=None,components=()):
        ensure_result_final(complete=complete,published=published)
        cr=self.queries.assert_student_eligible(student_account_id,i,offering_id)
        target=CourseRegistrationState.VALIDATED if passed else CourseRegistrationState.FAILED
        self.repo.set_course_registration_state(cr.id,target)
        if gradebook_id is not None:
            x=PublishedCourseResult.publish(uuid4().hex,i,registration=cr,student_account_id=student_account_id,offering_id=offering_id,gradebook_id=gradebook_id,percent=percent,passed=passed,components=components,published_by=a,now=self.now())
            self.repo.save_published_result(x)
        self._audit(a,'academic_delivery.course_result.recorded','student_course_registration',cr.id,{'state':target.value,'offering_id':offering_id,'gradebook_id':gradebook_id})
        return target

    @transactional
    def record_resit_result(self, a, i, student_id, course_registration_id, *, attempt, source_id, obtained_percent, percent, passed):
        """A new attempt beside the former ones; the caller has checked who publishes."""
        previous = next((r for r in self.repo.published_results(i, student_id)
                         if r.course_registration_id == course_registration_id), None)
        if not previous: raise ValueError('academic_delivery_result_not_found')
        x = previous.taken_again(uuid4().hex, attempt=attempt, source_id=source_id, obtained_percent=obtained_percent,
                                 percent=percent, passed=passed, published_by=a, now=self.now())
        self.repo.set_course_registration_state(course_registration_id, CourseRegistrationState.VALIDATED if passed else CourseRegistrationState.FAILED)
        self.repo.save_published_result(x)
        self._audit(a, 'academic_delivery.resit_result.recorded', 'student_course_registration', course_registration_id, {'attempt': attempt, 'passed': passed, 'source': source_id})
        return x

    def assert_student_eligible(self, *args, **kwargs):
        """Callers that also record results get the read check from the same object."""
        return self.queries.assert_student_eligible(*args, **kwargs)

    def is_dispensed(self, *args):
        return self.queries.is_dispensed(*args)

    def assert_published_result_readable(self, *args, **kwargs):
        return self.queries.assert_published_result_readable(*args, **kwargs)
