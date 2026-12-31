"""Read side of student success: never writes."""
from datetime import date
from app.modules.access_control.application.contracts import Permission as P, may, may_somewhere, units_of
from app.modules.student_success.application.ports import CampusAccess


class StudentSuccessQueries:
 def __init__(self,repo,campus:CampusAccess,student_repo,now):self.repo=repo;self.campus=campus;self.students=student_repo;self.now=now
 def _member(self,a,i):
  m=self.campus.active_member(i,a)
  if not m:raise PermissionError('success_membership_required')
  return m
 def _staff(self,a,i,permission,sid=None):
  m=self._member(a,i)
  if not may_somewhere(m,permission):raise PermissionError('success_staff_required')
  if sid and not may(m,permission,lambda:self._student(i,sid).program_unit_id):raise PermissionError('success_staff_required')
  return m
 def _student(self,i,sid):
  x=self.students.get(sid)
  if not x or x.institution_id!=i:raise ValueError('success_student_not_found')
  return x
 def get(self,a,i,cid):
  m=self._member(a,i);c=self.repo.get(cid)
  if not c or c.institution_id!=i:raise ValueError('success_case_not_found')
  if not may(m,P.SUCCESS_VIEW,lambda:self._student(i,c.student_id).program_unit_id) and self._student(i,c.student_id).account_id!=a:raise PermissionError('success_case_forbidden')
  return c
 def list(self,a,i,sid=None):
  m=self._member(a,i)
  if not may_somewhere(m,P.SUCCESS_VIEW):
   own=self.students.by_account(i,a)
   if not own:raise PermissionError('success_case_forbidden')
   if sid and sid!=own.id:raise PermissionError('success_case_forbidden')
   sid=own.id
  elif sid:self._student(i,sid)
  rows=self.repo.list(i,sid)
  if units_of(m,P.SUCCESS_VIEW) is None or not may_somewhere(m,P.SUCCESS_VIEW):return rows
  return [c for c in rows if may(m,P.SUCCESS_VIEW,self._student(i,c.student_id).program_unit_id)]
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
  self._staff(a,i,P.SUCCESS_DASHBOARD);return self.repo.dashboard(i,date.today().isoformat())
