"""Read side of the gradebook: nothing here writes."""
from app.modules.student_holds.application.contracts import Process
from app.modules.student_holds.application.ports import StudentHolds
from app.modules.access_control.application.contracts import Permission as P
from app.modules.gradebook.application.access import GradebookAccess
from app.modules.gradebook.domain.model import *
from app.modules.gradebook.domain.policies import is_student, compute_result


class GradebookQueries:
 def __init__(self,repo,access:GradebookAccess,holds:StudentHolds):self.repo=repo;self.access=access;self.holds=holds
 def result(self,a,i,gid,student=None):
  g=self.repo.gradebook(i,gid)
  if not g:raise ValueError('gradebook_not_found')
  stu=student or a
  if student:self.access.staff(a,i,g.offering_id,P.MARKS_VIEW)
  else:
   if not g.is_published:raise PermissionError('gradebook_results_not_published')
   self.access.published_result(a,i,g.offering_id,g.id);self.holds.ensure_account_clear(i,a,Process.MARKS)
  return compute_result(g,self.repo.components(g.id),self.repo.marks(g.id,stu),stu)

 def staff_detail(self,a,i,o):
  self.access.staff(a,i,o,P.MARKS_VIEW)
  offering=self.access.teaching.offering(i,o)
  if not offering:raise ValueError('offering_not_found')
  g=self.repo.for_offering(i,o)
  students=[]
  for account_id in self.access.campus.cohort_student_ids(offering.cohort_id):
   person=self.people(i,account_id) if getattr(self,'people',None) else {}
   students.append({'account_id':account_id,'display_name':person.get('display_name'),'matricule':person.get('matricule')})
  return {'gradebook':g,'students':students,'components':self.repo.components(g.id) if g else (),
          'marks':self.repo.marks(g.id) if g else (), 'sessions':self.repo.sessions_for_gradebook(i,g.id) if g else ()}
 def student_view(self,a,i,o):
  member=self.access.member(a,i)
  if not is_student(member.role):raise PermissionError('gradebook_student_required')
  g=self.repo.for_offering(i,o)
  if not g or not g.is_published:raise PermissionError('gradebook_results_not_published')
  return self.result(a,i,g.id)

 def student_assessment_board(self,a,i,o):
  member=self.access.member(a,i)
  if not is_student(member.role):raise PermissionError('gradebook_student_required')
  offering=self.access.teaching.offering(i,o)
  if not offering or not offering.is_published:raise PermissionError('gradebook_student_enrollment_required')
  g=self.repo.for_offering(i,o)
  if g and g.is_published:
   result=self.result(a,i,g.id)
  else:
   self.access.student(a,i,o)
   result=None
  components={c.id:c.title for c in self.repo.components(g.id)} if g else {}
  sessions=[{'session':s,'title':components[s.component_id]} for s in self.repo.sessions_for_gradebook(i,g.id) if s.component_id in components] if g else []
  return {'result':result,'sessions':sessions}
