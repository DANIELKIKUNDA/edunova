from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
class GradebookState(StrEnum): DRAFT='draft'; OPEN='open'; LOCKED='locked'; PUBLISHED='published'; ARCHIVED='archived'
class ComponentKind(StrEnum): ASSIGNMENT='assignment'; TEST='test'; EXAM='exam'; PRACTICAL='practical'; ORAL='oral'; OTHER='other'
class MarkState(StrEnum): DRAFT='draft'; VALIDATED='validated'; VOID='void'
class AttendanceOutcome(StrEnum): PRESENT='present'; ABSENT='absent'; JUSTIFIED_ABSENCE='justified_absence'; EXEMPT='exempt'
class ExamSessionKind(StrEnum): REGULAR='regular'; MAKEUP='makeup'; SPECIAL='special'
class ExamSessionState(StrEnum): DRAFT='draft'; SCHEDULED='scheduled'; CLOSED='closed'; CANCELLED='cancelled'
DEFAULT_PASS_PERCENT=50
@dataclass(frozen=True,slots=True)
class Gradebook:
 id:str;institution_id:str;offering_id:str;title:str;state:GradebookState;pass_percent:float;row_version:int;created_by:str;created_at:datetime;updated_at:datetime

 @staticmethod
 def create(id,institution_id,offering_id,title,pass_percent,created_by,now):
  if not 0<=pass_percent<=100:raise ValueError('gradebook_invalid_pass_percent')
  return Gradebook(id,institution_id,offering_id,title.strip() or 'Résultats académiques',GradebookState.DRAFT,float(pass_percent),1,created_by,now,now)
 @staticmethod
 def ensure_none_for_offering(existing):
  if existing:raise ValueError('gradebook_already_exists')
 @property
 def is_published(self):return self.state==GradebookState.PUBLISHED
 def ensure_version(self,expected_version):
  if self.row_version!=expected_version:raise ValueError('gradebook_concurrent_modification')
 def _moved_to(self,state,now):
  return replace(self,state=state,row_version=self.row_version+1,updated_at=now)
 def new_component(self,id,existing,*,title,kind,weight_percent,max_score,source_assignment_id,now):
  """Structure is editable only in draft and weights can never exceed 100 %."""
  if weight_percent<=0 or max_score<=0:raise ValueError('gradebook_invalid_component')
  if sum(c.weight_percent for c in existing)+weight_percent>100.0001:raise ValueError('gradebook_weight_overflow')
  return GradeComponent(id,self.institution_id,self.id,title.strip(),ComponentKind(kind),float(weight_percent),float(max_score),source_assignment_id,len(existing)+1,now)
 def ensure_structure_editable(self):
  if self.state!=GradebookState.DRAFT:raise ValueError('gradebook_structure_locked')
 def open(self,expected_version,components,now):
  self.ensure_version(expected_version)
  if self.state!=GradebookState.DRAFT:raise ValueError('gradebook_invalid_transition')
  if abs(sum(c.weight_percent for c in components)-100)>1e-6:raise ValueError('gradebook_weights_must_total_100')
  return self._moved_to(GradebookState.OPEN,now)
 def lock(self,expected_version,now):
  self.ensure_version(expected_version)
  if self.state!=GradebookState.OPEN:raise ValueError('gradebook_invalid_transition')
  return self._moved_to(GradebookState.LOCKED,now)
 def unlock(self,expected_version,reason,now):
  self.ensure_version(expected_version)
  if self.state!=GradebookState.LOCKED or not reason.strip():raise ValueError('gradebook_invalid_unlock')
  return self._moved_to(GradebookState.OPEN,now)
 def ensure_marks_writable(self):
  if self.state==GradebookState.LOCKED:raise ValueError('gradebook_locked')
  if self.state!=GradebookState.OPEN:raise ValueError('gradebook_not_open')
 def ensure_publishable(self,expected_version):
  self.ensure_version(expected_version)
  if self.state!=GradebookState.LOCKED:raise ValueError('gradebook_deliberation_lock_required')
 def publish(self,now):
  return self._moved_to(GradebookState.PUBLISHED,now)
 def retract(self,expected_version,reason,now,*,canonical_results_recorded=False):
  if self.state!=GradebookState.PUBLISHED or self.row_version!=expected_version or not reason.strip():raise ValueError('gradebook_invalid_retraction')
  # Retraction must not leave canonical course registrations marked VALIDATED/FAILED:
  # until a governed reversal exists, refuse it.
  if canonical_results_recorded:raise ValueError('gradebook_canonical_result_reversal_required')
  return self._moved_to(GradebookState.OPEN,now)
@dataclass(frozen=True,slots=True)
class GradeComponent:
 id:str;institution_id:str;gradebook_id:str;title:str;kind:ComponentKind;weight_percent:float;max_score:float;source_assignment_id:str|None;position:int;created_at:datetime
 @staticmethod
 def ensure_fed_by_assignment(gradebook,component,gradebook_id):
  if not gradebook or not component or component.gradebook_id!=gradebook_id or not component.source_assignment_id:raise ValueError('gradebook_assignment_component_required')
 @staticmethod
 def ensure_source_belongs_to(gradebook,assignment):
  if not assignment or assignment.offering_id!=gradebook.offering_id:raise ValueError('gradebook_assignment_source_mismatch')
@dataclass(frozen=True,slots=True)
class StudentMark:
 id:str;institution_id:str;gradebook_id:str;component_id:str;student_account_id:str;score:float|None;state:MarkState;source_ref:str|None;validated_by:str|None;row_version:int;created_at:datetime;updated_at:datetime;attendance:AttendanceOutcome=AttendanceOutcome.PRESENT;note:str|None=None

 @staticmethod
 def record(new_id,previous,component,student_account_id,*,score,attendance,note,validate,source_ref,author,now):
  """A present student has a score within the scale; anyone else has none,
  and an excused student needs a written reason."""
  attendance=AttendanceOutcome(attendance)
  if attendance==AttendanceOutcome.PRESENT:
   if score is None or not 0<=score<=component.max_score:raise ValueError('gradebook_invalid_score')
  elif score is not None:raise ValueError('gradebook_nonpresent_score_forbidden')
  if attendance in {AttendanceOutcome.JUSTIFIED_ABSENCE,AttendanceOutcome.EXEMPT} and not (note or '').strip():raise ValueError('gradebook_nonpresent_reason_required')
  return StudentMark(previous.id if previous else new_id,component.institution_id,component.gradebook_id,component.id,student_account_id,
   float(score) if score is not None else None,MarkState.VALIDATED if validate else MarkState.DRAFT,source_ref,author if validate else None,
   previous.row_version+1 if previous else 1,previous.created_at if previous else now,now,attendance,(note or '').strip() or None)
@dataclass(frozen=True,slots=True)
class ExamSession:
 id:str;institution_id:str;gradebook_id:str;component_id:str;kind:ExamSessionKind;state:ExamSessionState;starts_at:datetime;ends_at:datetime;room:str|None;instructions:str|None;row_version:int;created_by:str;created_at:datetime;updated_at:datetime

 @staticmethod
 def schedule(id,component,others,*,kind,starts_at,ends_at,room,instructions,created_by,now):
  if component.kind not in {ComponentKind.EXAM,ComponentKind.TEST,ComponentKind.ORAL,ComponentKind.PRACTICAL}:raise ValueError('gradebook_session_component_kind_invalid')
  if ends_at<=starts_at:raise ValueError('gradebook_session_time_invalid')
  if any(e.overlaps(starts_at,ends_at) for e in others):raise ValueError('gradebook_exam_session_overlap')
  return ExamSession(id,component.institution_id,component.gradebook_id,component.id,ExamSessionKind(kind),ExamSessionState.SCHEDULED,starts_at,ends_at,(room or '').strip() or None,(instructions or '').strip() or None,1,created_by,now,now)
 def overlaps(self,starts_at,ends_at):
  return self.state!=ExamSessionState.CANCELLED and starts_at<self.ends_at and ends_at>self.starts_at
 def transition(self,expected_version,target,reason,now):
  if self.row_version!=expected_version:raise ValueError('gradebook_concurrent_modification')
  target=ExamSessionState(target)
  if self.state!=ExamSessionState.SCHEDULED or target not in {ExamSessionState.CLOSED,ExamSessionState.CANCELLED}:raise ValueError('gradebook_exam_session_invalid_transition')
  if target==ExamSessionState.CANCELLED and not (reason or '').strip():raise ValueError('gradebook_exam_session_cancel_reason_required')
  return replace(self,state=target,row_version=self.row_version+1,updated_at=now)
@dataclass(frozen=True,slots=True)
class AcademicResult:
 gradebook_id:str;student_account_id:str;percent:float;passed:bool;complete:bool;components:tuple[str,...];published:bool
