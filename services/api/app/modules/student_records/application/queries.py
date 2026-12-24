"""Read side of the student records: nothing here writes."""
from app.modules.student_records.domain.policies import sees_only_own_dossier


class StudentRecordQueries:
 def __init__(self,repo,access):self.repo=repo;self.access=access
 def _member(self,a,i):
  m=self.access.active_member(i,a)
  if not m:raise PermissionError('campus_membership_required')
  return m
 def dossier(self,a,i,sid):
  m=self._member(a,i);s=self.repo.get(sid)
  if not s or s.institution_id!=i:raise ValueError('student_record_not_found')
  if sees_only_own_dossier(m.role) and s.account_id!=a:raise PermissionError('student_record_forbidden')
  return {'student':s,'registrations':self.repo.registrations(sid),'courses':self.repo.course_registrations(sid),'events':self.repo.events(sid),'administrative_history':self.repo.administrative_history(sid)}
 def my_dossier(self,a,i):
  self._member(a,i);s=self.repo.by_account(i,a)
  if not s:raise ValueError('student_record_not_found')
  return self.dossier(a,i,s.id)
