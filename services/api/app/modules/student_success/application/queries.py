"""Read side of student success: never writes."""
from datetime import date
from app.modules.campus.application.contracts import MemberRole
from app.modules.student_success.application.ports import CampusAccess
STAFF={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN,MemberRole.ACADEMIC_ADMIN,MemberRole.TEACHER}
CATEGORIES={'academic','attendance','engagement','wellbeing','other'}
SEVERITIES={'low','medium','high'}
TRANSITIONS={'open':{'in_progress','closed'},'in_progress':{'resolved','closed'},'resolved':{'closed','in_progress'},'closed':set()}


class StudentSuccessQueries:
 def __init__(self,repo,campus:CampusAccess,student_repo,now):self.repo=repo;self.campus=campus;self.students=student_repo;self.now=now
 def _member(self,a,i):
  m=self.campus.active_member(i,a)
  if not m:raise PermissionError('success_membership_required')
  return m
 def _staff(self,a,i):
  m=self._member(a,i)
  if m.role not in STAFF:raise PermissionError('success_staff_required')
  return m
 def _student(self,i,sid):
  x=self.students.get(sid)
  if not x or x.institution_id!=i:raise ValueError('success_student_not_found')
  return x
 def get(self,a,i,cid):
  m=self._member(a,i);c=self.repo.get(cid)
  if not c or c.institution_id!=i:raise ValueError('success_case_not_found')
  if m.role not in STAFF and self._student(i,c.student_id).account_id!=a:raise PermissionError('success_case_forbidden')
  return c
 def list(self,a,i,sid=None):
  m=self._member(a,i)
  if m.role not in STAFF:
   own=self.students.by_account(i,a)
   if not own:raise PermissionError('success_case_forbidden')
   if sid and sid!=own.id:raise PermissionError('success_case_forbidden')
   sid=own.id
  elif sid:self._student(i,sid)
  return self.repo.list(i,sid)
 def timeline(self,a,i,cid):
  self.get(a,i,cid);return self.repo.events(cid)
 def get_plan(self,a,i,cid):
  self.get(a,i,cid);p=self.repo.active_plan(cid)
  if not p:raise ValueError('success_active_plan_not_found')
  return p
 def list_actions(self,a,i,cid):
  p=self.get_plan(a,i,cid);return self.repo.actions(p.id)
 def assessments(self,a,i,cid):
  p=self.get_plan(a,i,cid);return self.repo.assessments(p.id)
 def dashboard(self,a,i):
  self._staff(a,i);return self.repo.dashboard(i,date.today().isoformat())
