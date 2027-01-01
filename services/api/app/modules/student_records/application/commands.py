"""Write side of the student records: every method changes state."""
from dataclasses import replace
import json
from uuid import uuid4

from app.modules.student_records.domain.model import *
from app.modules.access_control.application.contracts import Permission
from app.modules.access_control.application.ports import AccessRights
from app.modules.student_holds.application.contracts import Process
from app.modules.student_holds.application.ports import StudentHolds
from app.shared.application.ports.unit_of_work import transactional
from app.modules.student_records.domain.policies import (
    ensure_academic_year_progresses, ensure_active_record, ensure_administrative_reason, ensure_admitted,
    ensure_cohort_fits_campaign, ensure_cohort_follows_admitted_curriculum, ensure_cohort_has_curriculum,
    ensure_compatible_cohort, ensure_no_existing_record, ensure_previous_registration_closed, ensure_may,
)

from app.modules.student_records.domain.cycles import ensure_may_return, ensure_year_is_new
from app.modules.student_records.domain.student_lists import Place
from app.modules.student_records.domain.year_moves import closes, earned_codes, ensure_follows_decision, same_level, state_in_new_year


class StudentRecordCommands:
 def __init__(self,repo,access,campus,admissions,academic,unit_of_work,now,rights:AccessRights,holds:StudentHolds,audit=None,standings=None):self.standings=standings;self.rights=rights;self.holds=holds;self.repo=repo;self.access=access;self.campus=campus;self.admissions=admissions;self.academic=academic;self.unit_of_work=unit_of_work;self.now=now;self.audit=audit
 def _may(self,a,i,permission,unit_id):
  if not self.access.active_member(i,a):raise PermissionError('campus_membership_required')
  ensure_may(self.rights.rights_of(i,a).allows_for(permission,unit_id))
 def _student(self,a,i,sid,permission):
  s=self.repo.get_for_update(sid)
  if not s or s.institution_id!=i:
   self._may(a,i,permission,None);raise ValueError('student_record_not_found')
  self._may(a,i,permission,s.program_unit_id);return s
 @transactional
 def matriculate(self,a,i,review_id,cohort_id):
  applicant=self.admissions.admitted_applicant(i,review_id);self._may(a,i,Permission.RECORDS_MATRICULATE,applicant.program_unit_id if applicant else None)
  ensure_admitted(applicant)
  old=self.repo.by_admission(review_id)
  if old:return old
  co=self.access.cohort(i,cohort_id)
  ensure_cohort_fits_campaign(applicant,co)
  ensure_cohort_follows_admitted_curriculum(self.academic.cohort_curriculum_id(i,cohort_id),applicant)
  former=self.repo.by_account(i,applicant.account_id)
  if former:
   former=self.repo.get_for_update(former.id);ensure_may_return(former);self.holds.ensure_clear(i,former.id,Process.REGISTRATION)
   return self.start_cycle(a,i,former,Place(cohort_id,co.id,'',applicant.program_unit_id,applicant.academic_year_id,applicant.curriculum_id),review_id,applicant.application_id)
  # Every refusal of Campus happens before the first write.
  self.campus.ensure_can_admit(a,i,applicant.account_id)
  matricule=self._new_matricule(i,applicant.academic_year_id);n=self.now();s=StudentRecord(uuid4().hex,i,applicant.account_id,matricule,review_id,applicant.application_id,applicant.program_unit_id,applicant.curriculum_id,cohort_id,applicant.given_names,applicant.family_name,applicant.birth_date,applicant.nationality_code,applicant.email,applicant.phone_number,StudentState.ACTIVE,1,n,n);self.repo.save(s)
  self.campus.admit_student(a,i,account_id=applicant.account_id,unit_id=applicant.program_unit_id,cohort_id=cohort_id)
  self._first_registration(a,s,applicant.academic_year_id,'matriculated');return s
 @transactional
 def enrol_listed(self,a,i,place,person,account_id):
  """Someone the institution already enrolled on paper: no admission file, the same record as the others."""
  self._may(a,i,Permission.RECORDS_MATRICULATE,place.program_unit_id)
  ensure_no_existing_record(self.repo.by_account(i,account_id))
  matricule=person.matricule or self._new_matricule(i,place.academic_year_id);n=self.now()
  s=StudentRecord(uuid4().hex,i,account_id,matricule,None,None,place.program_unit_id,place.curriculum_id,place.id,person.given_names,person.family_name,person.birth_date,None,person.email,person.phone_number,StudentState.ACTIVE,1,n,n);self.repo.save(s)
  self.campus.admit_student(a,i,account_id=account_id,unit_id=place.program_unit_id,cohort_id=place.id)
  self._first_registration(a,s,place.academic_year_id,'listed');return s
 @transactional
 def change_state(self,a,i,sid,expected,state,note=None):
  s=self._student(a,i,sid,Permission.RECORDS_STATE)
  s.ensure_version(expected)
  y=s.change_state(state,self.now());self.repo.save(y,s.row_version);self._event(a,y,'state_changed',s.state,note);self._audit(a,'student.state_changed',y,{'from':s.state.value,'to':y.state.value});return y
 @transactional
 def register_academic_year(self,a,i,sid,cohort_id,reason=None):
  """One student; departing from the decision of the jury is allowed for a written reason."""
  s=self._student(a,i,sid,Permission.RECORDS_REENROL)
  ensure_active_record(s,i)
  co=self.access.cohort(i,cohort_id)
  ensure_compatible_cohort(co,s)
  curriculum_id=self.academic.cohort_curriculum_id(i,cohort_id)
  ensure_cohort_has_curriculum(curriculum_id)
  old=self.repo.registration(sid,co.academic_period_id)
  if old:return old
  regs=self.repo.registrations(sid)
  ensure_previous_registration_closed(regs)
  self.holds.ensure_clear(i,sid,Process.REGISTRATION)
  earned=frozenset()
  if regs:
   previous=self.access.period(i,regs[-1].academic_year_id)
   current=self.access.period(i,co.academic_period_id)
   ensure_academic_year_progresses(previous,current)
   if self.standings:
    standing=self.standings.of_year(i,regs[-1]);earned=standing.earned
    levels=[getattr(self.access.cohort_label(i,x),'code',None) for x in (regs[-1].cohort_id,cohort_id)]
    ensure_follows_decision(standing.verdict,same_level(*levels),reason)
  reg=self._next_registration(a,i,s,co.academic_period_id,cohort_id,curriculum_id,earned,'academic_year_registered')
  if reason:self._history(a,s,'academic_year_registered',reason,None,{'cohort_id':cohort_id})
  return reg
 @transactional
 def move_to_year(self,a,i,sid,place,move):
  """The year that ends is closed, and the next one opened, as the jury decided."""
  s=self._student(a,i,sid,Permission.RECORDS_REENROL);ensure_active_record(s,i)
  old=self.repo.registrations(sid)[-1];earned=self.standings.of_year(i,old).earned
  if closes(old):
   self.repo.save_registration(old.change_state(RegistrationState.COMPLETED),old.row_version)
  return self._next_registration(a,i,s,place.academic_year_id,place.id,place.curriculum_id,earned,f'year_{move.value}',place.name)
 @transactional
 def graduate(self,a,i,sid,note):
  """Called once the degree is in the register: the last year closes and the file ends well."""
  s=self.repo.get_for_update(sid)
  for reg in self.repo.registrations(sid):
   if closes(reg):self.repo.save_registration(reg.change_state(RegistrationState.COMPLETED),reg.row_version)
  return self._file(a,s,s.graduated(self.now()),'graduated',note)
 @transactional
 def reopen_graduate(self,a,i,sid,cycle,reason):
  s=self.repo.get_for_update(sid);y=s.reopened(cycle,self.now())
  return self._file(a,s,replace(s,row_version=s.row_version+1) if y is s else y,'degree_withdrawn',reason)
 def _file(self,a,s,y,event,note):
  self.repo.save(y,s.row_version);self._event(a,y,event,s.state,note);self._audit(a,f'student.{event}',y,{'note':note});return y
 @transactional
 def start_cycle(self,a,i,s,place,review_id=None,application_id=None):
  """Former student, same file and number. The callers have checked who may come back, and the holds."""
  regs=self.repo.registrations(s.id)
  ensure_year_is_new(self.repo.registration(s.id,place.academic_year_id))
  ensure_previous_registration_closed(regs)
  if regs:ensure_academic_year_progresses(self.access.period(i,regs[-1].academic_year_id),self.access.period(i,place.academic_year_id))
  self.campus.ensure_can_admit(a,i,s.account_id)
  y=s.in_next_cycle(place,self.now(),review_id,application_id);self.repo.save(y,s.row_version)
  self._history(a,y,'cycle_started',f'Cycle {y.cycle}',{'program_unit_id':s.program_unit_id,'admission_review_id':s.admission_review_id,'state':s.state.value},{'program_unit_id':y.program_unit_id,'admission_review_id':review_id})
  self.campus.move_student(a,i,account_id=s.account_id,unit_id=place.program_unit_id,cohort_id=place.id)
  self._first_registration(a,y,place.academic_year_id,'cycle_started',s.state);return y
 def _next_registration(self,a,i,s,year_id,cohort_id,curriculum_id,earned,event,note=None):
  self.campus.ensure_can_enroll(a,i,s.account_id)
  kept=earned_codes(self.repo.course_registrations(s.id),earned)
  n=self.now();reg=AcademicRegistration(uuid4().hex,s.id,i,year_id,cohort_id,curriculum_id,RegistrationState.ENROLLED,a,n,1,s.cycle);self.repo.save_registration(reg);self._snapshot_courses(s,reg,kept)
  y=replace(s,cohort_id=cohort_id,curriculum_id=curriculum_id,row_version=s.row_version+1,updated_at=n);self.repo.save(y,s.row_version);self.campus.enroll_student(a,i,account_id=s.account_id,cohort_id=cohort_id);self._event(a,y,event,s.state,note or cohort_id);self._audit(a,f'student.{event}',y,{'cohort_id':cohort_id,'academic_year_id':year_id,'courses_kept':len(kept)});return reg
 @transactional
 def correct_identity(self,a,i,sid,expected,reason,**changes):
  s=self._student(a,i,sid,Permission.RECORDS_CORRECT)
  s.ensure_version(expected)
  changes=s.identity_changes(changes)
  before={k:getattr(s,k) for k in changes};n=self.now();y=replace(s,**changes,row_version=s.row_version+1,updated_at=n);self.repo.save(y,s.row_version);self._history(a,y,'identity_correction',reason,before,changes);self._event(a,y,'identity_corrected',s.state,reason);self._audit(a,'student.identity_corrected',y,{'fields':sorted(changes)});return y
 @transactional
 def change_registration_state(self,a,i,sid,registration_id,expected,state,reason):
  ensure_administrative_reason(reason)
  s=self._student(a,i,sid,Permission.RECORDS_REGISTRATION_STATE)
  reg=next((x for x in self.repo.registrations(sid) if x.id==registration_id),None)
  if not reg or reg.institution_id!=i:raise ValueError('student_registration_not_found')
  reg.ensure_version(expected)
  y=reg.change_state(state);target=y.state;self.repo.save_registration(y,reg.row_version);self._history(a,s,'registration_state_changed',reason,{'registration_id':reg.id,'state':reg.state.value},{'registration_id':reg.id,'state':target.value});self._event(a,s,'registration_state_changed',s.state,f'{reg.state.value}->{target.value}: {reason}');self._audit(a,'student.registration_state_changed',s,{'registration_id':reg.id,'from':reg.state.value,'to':target.value});return y
 def _new_matricule(self,i,year_id):
  slug=self.access.public_institution(i).slug;year=self.access.period(i,year_id);prefix=f'{slug[:8].strip("-").upper()}-{year.starts_on.year}'
  matricule=self.repo.next_matricule(i,year_id,prefix)
  while self.repo.matricule_taken(i,matricule):matricule=self.repo.next_matricule(i,year_id,prefix)
  return matricule
 def _first_registration(self,a,s,year_id,event,old=None):
  reg=AcademicRegistration(uuid4().hex,s.id,s.institution_id,year_id,s.cohort_id,s.curriculum_id,RegistrationState.ENROLLED,a,self.now(),1,s.cycle);self.repo.save_registration(reg);self._snapshot_courses(s,reg);self._event(a,s,event,old);self._audit(a,f'student.{event}',s,{'matricule':s.matricule,'cohort_id':s.cohort_id})
 def _snapshot_courses(self,s,reg,earned=frozenset()):
  courses=self.academic.courses(reg.curriculum_id);rows=[StudentCourseRegistration(uuid4().hex,reg.id,s.id,c.id,c.semester,c.code,c.title,c.credits,state_in_new_year(c,earned),self.now()) for c in courses];self.repo.save_course_registrations(rows);return rows
 def _history(self,a,s,action,reason,before=None,after=None):
  ensure_administrative_reason(reason)
  h=StudentAdministrativeHistory(uuid4().hex,s.id,s.institution_id,a,action,reason.strip(),json.dumps(before,sort_keys=True,default=str) if before is not None else None,json.dumps(after,sort_keys=True,default=str) if after is not None else None,self.now());self.repo.add_administrative_history(h);return h
 def _event(self,a,s,event,old=None,note=None):self.repo.event(StudentEvent(uuid4().hex,s.id,a,event,old.value if hasattr(old,'value') else old,s.state.value,note,self.now()))
 def _audit(self,a,action,s,meta=None):
  if self.audit:self.audit.write(actor_id=a,action=action,entity_type='student_record',entity_id=s.id,metadata=meta or {})
