"""Write side of the student records: every method changes state."""
from dataclasses import replace
import json
from uuid import uuid4

from app.modules.campus.application.contracts import MemberRole
from app.modules.student_records.domain.model import *
from app.shared.application.ports.unit_of_work import transactional
from app.modules.student_records.domain.policies import (
    CLOSED_REGISTRATIONS, REGISTRATION_TRANSITIONS, STUDENT_TRANSITIONS,
)

WRITE = {MemberRole.OWNER, MemberRole.RECTOR, MemberRole.ADMIN, MemberRole.ACADEMIC_ADMIN}


class StudentRecordCommands:
 def __init__(self,repo,access,campus,admissions,academic,unit_of_work,now,audit=None):self.repo=repo;self.access=access;self.campus=campus;self.admissions=admissions;self.academic=academic;self.unit_of_work=unit_of_work;self.now=now;self.audit=audit
 def _auth(self,a,i):
  m=self.access.active_member(i,a)
  if not m:raise PermissionError('campus_membership_required')
  if m.role not in WRITE:raise PermissionError('campus_role_forbidden')
 @transactional
 def matriculate(self,a,i,review_id,cohort_id):
  self._auth(a,i);applicant=self.admissions.admitted_applicant(i,review_id)
  if not applicant:raise ValueError('student_admitted_review_required')
  old=self.repo.by_admission(review_id)
  if old:return old
  co=self.access.cohort(i,cohort_id)
  if not applicant.program_unit_id or not co or not co.active:raise ValueError('student_valid_campaign_cohort_required')
  if co.program_unit_id!=applicant.program_unit_id or co.academic_period_id!=applicant.academic_year_id:raise ValueError('student_cohort_campaign_mismatch')
  if self.academic.cohort_curriculum_id(i,cohort_id)!=applicant.curriculum_id:raise ValueError('student_cohort_curriculum_mismatch')
  if self.repo.by_account(i,applicant.account_id):raise ValueError('student_record_already_exists')
  # Every refusal of Campus happens before the first write.
  self.campus.ensure_can_admit(a,i,applicant.account_id)
  slug=self.access.public_institution(i).slug;year=self.access.period(i,applicant.academic_year_id);prefix=f'{slug[:8].upper()}-{year.starts_on.year}'
  matricule=self.repo.next_matricule(i,applicant.academic_year_id,prefix);n=self.now();s=StudentRecord(uuid4().hex,i,applicant.account_id,matricule,review_id,applicant.application_id,applicant.program_unit_id,applicant.curriculum_id,cohort_id,applicant.given_names,applicant.family_name,applicant.birth_date,applicant.nationality_code,applicant.email,applicant.phone_number,StudentState.ACTIVE,1,n,n);self.repo.save(s)
  self.campus.admit_student(a,i,account_id=applicant.account_id,unit_id=applicant.program_unit_id,cohort_id=cohort_id)
  reg=AcademicRegistration(uuid4().hex,s.id,i,applicant.academic_year_id,cohort_id,applicant.curriculum_id,RegistrationState.ENROLLED,a,n,1);self.repo.save_registration(reg);self._snapshot_courses(s,reg);self._event(a,s,'matriculated');self._audit(a,'student.matriculated',s,{'matricule':matricule,'cohort_id':cohort_id});return s
 @transactional
 def change_state(self,a,i,sid,expected,state,note=None):
  self._auth(a,i);s=self.repo.get(sid)
  if not s or s.institution_id!=i:raise ValueError('student_record_not_found')
  if s.row_version!=expected:raise ValueError('student_record_concurrent_modification')
  target=StudentState(state)
  if target not in STUDENT_TRANSITIONS[s.state]:raise ValueError('student_invalid_state_transition')
  n=self.now();y=replace(s,state=target,row_version=s.row_version+1,updated_at=n);self.repo.save(y,s.row_version);self._event(a,y,'state_changed',s.state,note);self._audit(a,'student.state_changed',y,{'from':s.state.value,'to':target.value});return y
 @transactional
 def register_academic_year(self,a,i,sid,cohort_id):
  self._auth(a,i);s=self.repo.get(sid)
  if not s or s.institution_id!=i or s.state!=StudentState.ACTIVE:raise ValueError('student_active_record_required')
  co=self.access.cohort(i,cohort_id)
  if not co or not co.active or co.program_unit_id!=s.program_unit_id:raise ValueError('student_compatible_cohort_required')
  curriculum_id=self.academic.cohort_curriculum_id(i,cohort_id)
  if not curriculum_id:raise ValueError('student_cohort_curriculum_required')
  old=self.repo.registration(sid,co.academic_period_id)
  if old:return old
  regs=self.repo.registrations(sid)
  if regs and regs[-1].state not in {RegistrationState.COMPLETED,RegistrationState.WITHDRAWN}:raise ValueError('student_previous_registration_must_be_closed')
  if regs:
   previous=self.access.period(i,regs[-1].academic_year_id)
   current=self.access.period(i,co.academic_period_id)
   if previous and current and current.starts_on<=previous.starts_on:raise ValueError('student_academic_year_must_progress')
  self.campus.ensure_can_enroll(a,i,s.account_id)
  n=self.now();reg=AcademicRegistration(uuid4().hex,sid,i,co.academic_period_id,cohort_id,curriculum_id,RegistrationState.ENROLLED,a,n,1);self.repo.save_registration(reg);self._snapshot_courses(s,reg)
  y=replace(s,cohort_id=cohort_id,curriculum_id=curriculum_id,row_version=s.row_version+1,updated_at=n);self.repo.save(y,s.row_version);self.campus.enroll_student(a,i,account_id=s.account_id,cohort_id=cohort_id);self._event(a,y,'academic_year_registered',s.state,cohort_id);self._audit(a,'student.academic_year_registered',y,{'cohort_id':cohort_id,'academic_year_id':co.academic_period_id});return reg
 @transactional
 def correct_identity(self,a,i,sid,expected,reason,**changes):
  self._auth(a,i);s=self.repo.get(sid)
  if not s or s.institution_id!=i:raise ValueError('student_record_not_found')
  if s.row_version!=expected:raise ValueError('student_record_concurrent_modification')
  allowed={'given_names','family_name','birth_date','nationality_code','email','phone_number'};changes={k:v for k,v in changes.items() if k in allowed and v is not None and v!=getattr(s,k)}
  if not changes:raise ValueError('student_identity_no_change')
  before={k:getattr(s,k) for k in changes};n=self.now();y=replace(s,**changes,row_version=s.row_version+1,updated_at=n);self.repo.save(y,s.row_version);self._history(a,y,'identity_correction',reason,before,changes);self._event(a,y,'identity_corrected',s.state,reason);self._audit(a,'student.identity_corrected',y,{'fields':sorted(changes)});return y
 @transactional
 def change_registration_state(self,a,i,sid,registration_id,expected,state,reason):
  if not reason or len(reason.strip())<3:raise ValueError('student_administrative_reason_required')
  self._auth(a,i);s=self.repo.get(sid)
  if not s or s.institution_id!=i:raise ValueError('student_record_not_found')
  reg=next((x for x in self.repo.registrations(sid) if x.id==registration_id),None)
  if not reg or reg.institution_id!=i:raise ValueError('student_registration_not_found')
  if reg.row_version!=expected:raise ValueError('student_registration_concurrent_modification')
  target=RegistrationState(state)
  if target not in REGISTRATION_TRANSITIONS[reg.state]:raise ValueError('student_invalid_registration_transition')
  y=replace(reg,state=target,row_version=reg.row_version+1);self.repo.save_registration(y,reg.row_version);self._history(a,s,'registration_state_changed',reason,{'registration_id':reg.id,'state':reg.state.value},{'registration_id':reg.id,'state':target.value});self._event(a,s,'registration_state_changed',s.state,f'{reg.state.value}->{target.value}: {reason}');self._audit(a,'student.registration_state_changed',s,{'registration_id':reg.id,'from':reg.state.value,'to':target.value});return y
 def _snapshot_courses(self,s,reg):
  courses=self.academic.courses(reg.curriculum_id);rows=[StudentCourseRegistration(uuid4().hex,reg.id,s.id,c.id,c.semester,c.code,c.title,c.credits,CourseRegistrationState.ENROLLED,self.now()) for c in courses];self.repo.save_course_registrations(rows);return rows
 def _history(self,a,s,action,reason,before=None,after=None):
  if not reason or len(reason.strip())<3:raise ValueError('student_administrative_reason_required')
  h=StudentAdministrativeHistory(uuid4().hex,s.id,s.institution_id,a,action,reason.strip(),json.dumps(before,sort_keys=True,default=str) if before is not None else None,json.dumps(after,sort_keys=True,default=str) if after is not None else None,self.now());self.repo.add_administrative_history(h);return h
 def _event(self,a,s,event,old=None,note=None):self.repo.event(StudentEvent(uuid4().hex,s.id,a,event,old.value if hasattr(old,'value') else old,s.state.value,note,self.now()))
 def _audit(self,a,action,s,meta=None):
  if self.audit:self.audit.write(actor_id=a,action=action,entity_type='student_record',entity_id=s.id,metadata=meta or {})
