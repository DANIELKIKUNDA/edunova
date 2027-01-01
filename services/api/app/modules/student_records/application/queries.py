"""Read side of the student records: nothing here writes."""
from app.modules.student_records.domain.policies import ensure_dossier_access, ensure_may_list
from app.modules.access_control.application.contracts import Permission
from app.modules.access_control.application.ports import AccessRights


class StudentRecordQueries:
 def __init__(self,repo,access,rights:AccessRights,accounts=None):self.accounts=accounts;self.repo=repo;self.access=access;self.rights=rights
 def _member(self,a,i):
  m=self.access.active_member(i,a)
  if not m:raise PermissionError('campus_membership_required')
  return m
 def list(self,a,i):
  self._member(a,i);units=self.rights.rights_of(i,a).units_for(Permission.RECORDS_VIEW)
  ensure_may_list(units)
  return [s for s in self.repo.list_by_institution(i) if units is None or s.program_unit_id in units]
 def dossier(self,a,i,sid):
  self._member(a,i);s=self.repo.get(sid)
  if not s or s.institution_id!=i:raise ValueError('student_record_not_found')
  ensure_dossier_access(self.rights.rights_of(i,a).allows_for(Permission.RECORDS_VIEW,s.program_unit_id),a,s.account_id)
  registrations=self.repo.registrations(sid)
  labels={}
  for registration in registrations:
   year=self.access.period_label(i,registration.academic_year_id)
   cohort=self.access.cohort_label(i,registration.cohort_id)
   labels[registration.id]={'academic_year_name':year.name if year else None,
                            'cohort_name':cohort.name if cohort else None,
                            'cohort_level':cohort.code if cohort else None}
  return {'awaits_owner':bool(self.accounts and self.accounts.waits_for_owner(s.account_id)),'student':s,'registrations':registrations,'registration_labels':labels,'courses':self.repo.course_registrations(sid),'events':self.repo.events(sid),'administrative_history':self.repo.administrative_history(sid)}
 def my_dossier(self,a,i):
  self._member(a,i);s=self.repo.by_account(i,a)
  if not s:raise ValueError('student_record_not_found')
  return self.dossier(a,i,s.id)
