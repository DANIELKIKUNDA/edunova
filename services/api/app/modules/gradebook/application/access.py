"""Rules of access shared by the commands and queries of the gradebook."""
from app.modules.gradebook.domain.policies import is_student, is_academic_staff,is_teacher


class GradebookAccess:
 def __init__(self,campus,teaching,delivery=None):self.campus=campus;self.teaching=teaching;self.delivery=delivery
 def member(self,a,i):
  m=self.campus.active_member(i,a)
  if not m:raise PermissionError('gradebook_active_membership_required')
  return m
 def staff(self,a,i,o):
  m=self.member(a,i)
  if is_academic_staff(m.role):return
  ta=self.teaching.assignment(o,a)
  if is_teacher(m.role) and ta and ta.active:return
  raise PermissionError('gradebook_staff_required')
 def student(self,a,i,o):
  self.member(a,i);off=self.teaching.offering(i,o)
  if not off:raise ValueError('offering_not_found')
  if self.delivery:
   self.delivery.assert_student_eligible(a,i,o);return
  if off.cohort_id not in self.campus.enrolled_cohort_ids(i,a):raise PermissionError('gradebook_student_enrollment_required')

 def published_result(self,a,i,offering_id,gradebook_id):
  member=self.member(a,i)
  if not is_student(member.role):raise PermissionError('gradebook_student_required')
  if self.delivery:return self.delivery.assert_published_result_readable(a,i,offering_id,gradebook_id)
  self.student(a,i,offering_id)
  return None
