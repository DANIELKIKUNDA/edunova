from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
class StudentState(StrEnum): ACTIVE='active'; SUSPENDED='suspended'; WITHDRAWN='withdrawn'; GRADUATED='graduated'; ARCHIVED='archived'
class RegistrationState(StrEnum): ENROLLED='enrolled'; SUSPENDED='suspended'; WITHDRAWN='withdrawn'; COMPLETED='completed'; CANCELLED='cancelled'
class StudentAdministrativeAction(StrEnum): IDENTITY_CORRECTION='identity_correction'; LEAVE_STARTED='leave_started'; LEAVE_ENDED='leave_ended'; REGISTRATION_STATE_CHANGED='registration_state_changed'
STUDENT_TRANSITIONS={
 StudentState.ACTIVE:{StudentState.SUSPENDED,StudentState.WITHDRAWN},
 StudentState.SUSPENDED:{StudentState.ACTIVE,StudentState.WITHDRAWN},
 StudentState.WITHDRAWN:{StudentState.ARCHIVED},
 StudentState.GRADUATED:{StudentState.ARCHIVED},
 StudentState.ARCHIVED:set(),
}
REGISTRATION_TRANSITIONS={
 RegistrationState.ENROLLED:{RegistrationState.SUSPENDED,RegistrationState.WITHDRAWN,RegistrationState.COMPLETED,RegistrationState.CANCELLED},
 RegistrationState.SUSPENDED:{RegistrationState.ENROLLED,RegistrationState.WITHDRAWN,RegistrationState.CANCELLED},
 RegistrationState.WITHDRAWN:set(),
 RegistrationState.COMPLETED:set(),
 RegistrationState.CANCELLED:set(),
}
IDENTITY_FIELDS=frozenset({'given_names','family_name','birth_date','nationality_code','email','phone_number'})
@dataclass(frozen=True)
class StudentRecord:
 id:str; institution_id:str; account_id:str; matricule:str; admission_review_id:str|None; application_id:str|None; program_unit_id:str; curriculum_id:str; cohort_id:str; given_names:str; family_name:str; birth_date:str|None; nationality_code:str|None; email:str|None; phone_number:str|None; state:StudentState; row_version:int; created_at:datetime; updated_at:datetime; cycle:int=1

 @property
 def is_active(self):return self.state==StudentState.ACTIVE
 def ensure_version(self,expected_version):
  if self.row_version!=expected_version:raise ValueError('student_record_concurrent_modification')
 def allowed_transitions(self):return tuple(sorted(s.value for s in STUDENT_TRANSITIONS[self.state]))
 def change_state(self,state,now):
  target=StudentState(state)
  if target not in STUDENT_TRANSITIONS[self.state]:raise ValueError('student_invalid_state_transition')
  return replace(self,state=target,row_version=self.row_version+1,updated_at=now)
 def graduated(self,now):
  """Only a degree written in the register leads here, never a state chosen by hand."""
  if not self.is_active:raise ValueError('student_active_record_required')
  return self._in(StudentState.GRADUATED,now)
 def reopened(self,cycle,now):
  """The degree of its present cycle no longer stands; an older one changes nothing to what is studied today."""
  return self._in(StudentState.ACTIVE,now) if self.state==StudentState.GRADUATED and self.cycle==cycle else self
 def in_next_cycle(self,place,now,review_id=None,application_id=None):
  """Another programme, in the same file and under the same number."""
  return replace(self._in(StudentState.ACTIVE,now),cycle=self.cycle+1,program_unit_id=place.program_unit_id,curriculum_id=place.curriculum_id,cohort_id=place.id,admission_review_id=review_id,application_id=application_id)
 def _in(self,state,now):return replace(self,state=state,row_version=self.row_version+1,updated_at=now)
 def identity_changes(self,requested):
  """Keeps the correctable fields whose value really differs."""
  changes={k:v for k,v in requested.items() if k in IDENTITY_FIELDS and v is not None and v!=getattr(self,k)}
  if not changes:raise ValueError('student_identity_no_change')
  return changes
@dataclass(frozen=True)
class AcademicRegistration:
 id:str; student_id:str; institution_id:str; academic_year_id:str; cohort_id:str; curriculum_id:str; state:RegistrationState; registered_by:str; registered_at:datetime; row_version:int; cycle:int=1

 def ensure_version(self,expected_version):
  if self.row_version!=expected_version:raise ValueError('student_registration_concurrent_modification')
 def allowed_transitions(self):return tuple(sorted(s.value for s in REGISTRATION_TRANSITIONS[self.state]))
 def change_state(self,state):
  target=RegistrationState(state)
  if target not in REGISTRATION_TRANSITIONS[self.state]:raise ValueError('student_invalid_registration_transition')
  return replace(self,state=target,row_version=self.row_version+1)
@dataclass(frozen=True)
class StudentEvent:
 id:str; student_id:str; actor_id:str; event_type:str; from_state:str|None; to_state:str|None; note:str|None; created_at:datetime
class CourseRegistrationState(StrEnum): ENROLLED='enrolled'; VALIDATED='validated'; FAILED='failed'; EXEMPTED='exempted'; WITHDRAWN='withdrawn'
@dataclass(frozen=True)
class StudentCourseRegistration:
 id:str; registration_id:str; student_id:str; curriculum_course_id:str; semester:int; course_code:str|None; course_title:str; credits:float|None; state:CourseRegistrationState; created_at:datetime

@dataclass(frozen=True)
class StudentAdministrativeHistory:
 id:str; student_id:str; institution_id:str; actor_id:str; action_type:str; reason:str; before_json:str|None; after_json:str|None; created_at:datetime
