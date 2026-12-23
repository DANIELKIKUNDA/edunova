"""Rules of access shared by the commands and queries of the gradebook."""
from app.modules.campus.application.contracts import MemberRole

ACADEMIC_STAFF={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN,MemberRole.ACADEMIC_ADMIN}


class GradebookAccess:
 def __init__(self,campus,teaching,delivery=None):self.campus=campus;self.teaching=teaching;self.delivery=delivery
 def member(self,a,i):
  m=self.campus.active_member(i,a)
  if not m:raise PermissionError('gradebook_active_membership_required')
  return m
 def staff(self,a,i,o):
  m=self.member(a,i)
  if m.role in ACADEMIC_STAFF:return
  ta=self.teaching.assignment(o,a)
  if m.role==MemberRole.TEACHER and ta and ta.active:return
  raise PermissionError('gradebook_staff_required')
 def student(self,a,i,o):
  self.member(a,i);off=self.teaching.offering(i,o)
  if not off:raise ValueError('offering_not_found')
  if self.delivery:
   self.delivery.assert_student_eligible(a,i,o);return
  if off.cohort_id not in self.campus.enrolled_cohort_ids(i,a):raise PermissionError('gradebook_student_enrollment_required')
