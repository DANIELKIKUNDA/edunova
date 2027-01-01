"""Rules of access shared by the commands and queries of the gradebook."""
from app.modules.access_control.application.contracts import may
from app.modules.gradebook.domain.policies import is_student,is_teacher


class GradebookAccess:
 def __init__(self,campus,teaching,delivery=None):self.campus=campus;self.teaching=teaching;self.delivery=delivery
 def member(self,a,i):
  m=self.campus.active_member(i,a)
  if not m:raise PermissionError('gradebook_active_membership_required')
  return m
 def _held(self,a,i,o,permission):
  m=self.member(a,i);ta=self.teaching.assignment(o,a)
  def unit():
   off=self.teaching.offering(i,o);cohort=self.campus.cohort(i,off.cohort_id) if off else None
   return cohort.program_unit_id if cohort else None
  return may(m,permission,unit,teaches=bool(is_teacher(m.role) and ta and ta.active))
 def staff(self,a,i,o,permission):
  if not self._held(a,i,o,permission):raise PermissionError('gradebook_staff_required')
 def supervisor(self,a,i,o,permission):
  """Undoing a lock or a publication is asked of whoever oversees the marks."""
  if not self._held(a,i,o,permission):raise PermissionError('gradebook_academic_admin_required')
 def student(self,a,i,o):
  self.member(a,i);off=self.teaching.offering(i,o)
  if not off:raise ValueError('offering_not_found')
  if self.delivery:
   self.delivery.assert_student_eligible(a,i,o);return
  if off.cohort_id not in self.campus.enrolled_cohort_ids(i,a):raise PermissionError('gradebook_student_enrollment_required')

 def students(self,i,offering):
  """The class, without those who already earned this course in a former year."""
  found=self.campus.cohort_student_ids(offering.cohort_id)
  return [s for s in found if not (self.delivery and self.delivery.is_dispensed(s,i,offering.id))]

 def expects(self,a,i,o):
  """Whether this course still expects a mark for the student."""
  try:self.student(a,i,o)
  except (PermissionError,ValueError):return False
  return True

 def published_result(self,a,i,offering_id,gradebook_id):
  member=self.member(a,i)
  if not is_student(member.role):raise PermissionError('gradebook_student_required')
  if self.delivery:return self.delivery.assert_published_result_readable(a,i,offering_id,gradebook_id)
  self.student(a,i,offering_id)
  return None
