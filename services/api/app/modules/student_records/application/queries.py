"""Read side of the student records: nothing here writes."""
from app.modules.student_records.domain.policies import ensure_dossier_access, can_manage_records


class StudentRecordQueries:
 def __init__(self,repo,access):self.repo=repo;self.access=access
 def _member(self,a,i):
  m=self.access.active_member(i,a)
  if not m:raise PermissionError('campus_membership_required')
  return m
 def list(self,a,i):
  member=self._member(a,i)
  if not can_manage_records(member.role):raise PermissionError('student_record_forbidden')
  return self.repo.list_by_institution(i)
 def dossier(self,a,i,sid):
  m=self._member(a,i);s=self.repo.get(sid)
  if not s or s.institution_id!=i:raise ValueError('student_record_not_found')
  ensure_dossier_access(m.role,a,s.account_id)
  registrations=self.repo.registrations(sid)
  labels={}
  for registration in registrations:
   year=self.access.period_label(i,registration.academic_year_id)
   cohort=self.access.cohort_label(i,registration.cohort_id)
   labels[registration.id]={'academic_year_name':year.name if year else None,
                            'cohort_name':cohort.name if cohort else None,
                            'cohort_level':cohort.code if cohort else None}
  return {'student':s,'registrations':registrations,'registration_labels':labels,'courses':self.repo.course_registrations(sid),'events':self.repo.events(sid),'administrative_history':self.repo.administrative_history(sid)}
 def my_dossier(self,a,i):
  self._member(a,i);s=self.repo.by_account(i,a)
  if not s:raise ValueError('student_record_not_found')
  return self.dossier(a,i,s.id)
