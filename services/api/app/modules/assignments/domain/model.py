import math
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
class AssignmentState(StrEnum):DRAFT='draft';SCHEDULED='scheduled';PUBLISHED='published';CLOSED='closed';GRADING='grading';RESULTS_PUBLISHED='results_published';ARCHIVED='archived'
class SubmissionState(StrEnum):DRAFT='draft';SUBMITTED='submitted';LATE='late';RETURNED='returned';GRADED='graded'
class AssignmentKind(StrEnum):INDIVIDUAL='individual';GROUP='group'
class QuestionKind(StrEnum):MCQ='mcq';TRUE_FALSE='true_false';NUMERIC='numeric';SYMBOLIC='symbolic';OPEN='open'
class ReviewState(StrEnum):NEEDS_REVIEW='needs_review';CLEARED='cleared';ESCALATED='escalated'
# States in which learners are told about the work and may hand it in.
OPEN_STATES=frozenset({AssignmentState.PUBLISHED,AssignmentState.SCHEDULED})
STUDENT_VISIBLE_STATES=frozenset({AssignmentState.SCHEDULED,AssignmentState.PUBLISHED,AssignmentState.CLOSED,AssignmentState.GRADING,AssignmentState.RESULTS_PUBLISHED})
MAX_ATTACHMENT_BYTES=20*1024*1024
# Campus roles (their string values) that act on any course of the institution.
ACADEMIC_STAFF_ROLES=frozenset({'owner','rector','admin','academic_admin','faculty_admin'})
DEFAULT_SIMILARITY_THRESHOLD=.75
MIN_SIMILARITY_WORD_CHARS=3

def manages_every_course(role):
 return role in ACADEMIC_STAFF_ROLES
def teaches_course(role,course_assignment):
 """A teacher acts only on a course actively assigned to them."""
 return bool(role=='teacher' and course_assignment and course_assignment.active)
def is_learner(role):
 return role=='student'
def is_offering_available(offering_state):
 """Learners reach the work of a published course offering only (teaching's string value)."""
 return offering_state=='published'
def similarity_tokens(text):
 """Distinct words long enough to be meaningful."""
 return {z for z in ''.join(ch.lower() if ch.isalnum() else ' ' for ch in text).split() if len(z)>=MIN_SIMILARITY_WORD_CHARS}
def similarity_score(a,b):
 """Jaccard index of two non-empty word sets."""
 return len(a&b)/len(a|b)

_TRANSITIONS={
 AssignmentState.DRAFT:{AssignmentState.SCHEDULED,AssignmentState.PUBLISHED,AssignmentState.ARCHIVED},
 AssignmentState.SCHEDULED:{AssignmentState.PUBLISHED,AssignmentState.CLOSED,AssignmentState.ARCHIVED},
 AssignmentState.PUBLISHED:{AssignmentState.CLOSED,AssignmentState.GRADING},
 AssignmentState.CLOSED:{AssignmentState.GRADING,AssignmentState.PUBLISHED},
 AssignmentState.GRADING:{AssignmentState.RESULTS_PUBLISHED,AssignmentState.CLOSED},
 AssignmentState.RESULTS_PUBLISHED:{AssignmentState.GRADING,AssignmentState.ARCHIVED},
 AssignmentState.ARCHIVED:set()}
@dataclass(frozen=True,slots=True)
class Assignment:
 id:str;institution_id:str;offering_id:str;title:str;instructions:str;kind:AssignmentKind;opens_at:datetime|None;due_at:datetime;closes_at:datetime|None;max_attempts:int;max_score:float;state:AssignmentState;row_version:int;created_by:str;created_at:datetime;updated_at:datetime

 @staticmethod
 def create(id,institution_id,offering_id,*,title,instructions,kind,opens_at,due_at,closes_at,max_attempts,max_score,created_by,now):
  if not title.strip() or max_attempts<1 or max_score<=0:raise ValueError('assignment_invalid')
  if opens_at and opens_at>=due_at:raise ValueError('assignment_invalid_dates')
  if closes_at and closes_at<due_at:raise ValueError('assignment_invalid_dates')
  return Assignment(id,institution_id,offering_id,title.strip(),instructions.strip(),AssignmentKind(kind),opens_at,due_at,closes_at,max_attempts,float(max_score),AssignmentState.DRAFT,1,created_by,now,now)
 @property
 def is_open_to_learners(self):return self.state in OPEN_STATES
 @property
 def is_in_grading(self):return self.state==AssignmentState.GRADING
 @property
 def has_published_results(self):return self.state==AssignmentState.RESULTS_PUBLISHED
 def ensure_version(self,expected_version):
  if self.row_version!=expected_version:raise ValueError('assignment_concurrent_modification')
 def _moved_to(self,state,now):
  return replace(self,state=state,row_version=self.row_version+1,updated_at=now)
 def new_criterion(self,id,position,*,label,description,max_points,now):
  if self.state!=AssignmentState.DRAFT:raise ValueError('assignment_rubric_locked')
  if not label.strip() or max_points<=0:raise ValueError('assignment_invalid_criterion')
  return RubricCriterion(id,self.institution_id,self.id,position,label.strip(),description.strip(),float(max_points),now)
 def new_auto_item(self,id,*,kind,prompt,expected_answer,points,tolerance,now):
  if self.state!=AssignmentState.DRAFT:raise ValueError('assignment_autograde_locked')
  kind=QuestionKind(kind)
  if not prompt.strip() or not expected_answer.strip() or points<=0:raise ValueError('assignment_invalid_auto_item')
  return AutoGradeItem(id,self.institution_id,self.id,kind,prompt.strip(),expected_answer.strip(),float(points),tolerance,now)
 def publish(self,expected_version,criteria,now):
  self.ensure_version(expected_version)
  total=sum(c.max_points for c in criteria)
  if total and abs(total-self.max_score)>1e-6:raise ValueError('assignment_rubric_total_mismatch')
  return self._moved_to(AssignmentState.SCHEDULED if self.opens_at and self.opens_at>now else AssignmentState.PUBLISHED,now)
 def transition(self,to_state,expected_version,now):
  self.ensure_version(expected_version)
  target=AssignmentState(to_state)
  if target not in _TRANSITIONS[self.state]:raise ValueError('assignment_invalid_transition')
  return self._moved_to(target,now)
 def ensure_submission_window(self,student_account_id,group_key,grants,now):
  """Open state and dates; after closing only a live reopening lets a learner in."""
  if not self.is_open_to_learners:raise ValueError('assignment_not_open')
  if self.opens_at and now<self.opens_at:raise ValueError('assignment_not_open')
  if self.closes_at and now>self.closes_at and not any(g.covers(student_account_id,group_key,now) for g in grants):raise ValueError('assignment_closed')
 def can_submit(self,student_account_id,attempts,grants,now):
  """`grants` returns the reopenings; they only matter once the work is closed."""
  if not self.is_open_to_learners:return False
  if self.opens_at and now<self.opens_at:return False
  if attempts>=self.max_attempts:return False
  if self.closes_at and now>self.closes_at:return any(g.covers(student_account_id,None,now) for g in grants())
  return True
 def ensure_can_receive_file(self,student_account_id,attempts,grants,now):
  """Files are only accepted while the student could still hand the work in."""
  if not self.can_submit(student_account_id,attempts,grants,now):raise ValueError('assignment_not_open')
 def ensure_group_member(self,student_account_id,group_key,group):
  if self.kind!=AssignmentKind.GROUP:return
  if not group_key:raise ValueError('assignment_group_required')
  if not group or student_account_id not in group.member_account_ids:raise PermissionError('assignment_group_membership_required')
 def new_submission(self,id,student_account_id,*,previous_attempts,group_key,text_content,attachment_refs,now):
  if previous_attempts>=self.max_attempts:raise ValueError('assignment_attempt_limit')
  refs=tuple(attachment_refs)
  if not text_content.strip() and not refs:raise ValueError('assignment_empty_submission')
  state=SubmissionState.LATE if now>self.due_at else SubmissionState.SUBMITTED
  return Submission(id,self.institution_id,self.id,student_account_id,group_key,previous_attempts+1,text_content.strip(),refs,state,now,1,now,now)
 def new_group(self,id,group_key,members,now):
  if self.kind!=AssignmentKind.GROUP:raise ValueError('assignment_not_group')
  ids=tuple(dict.fromkeys(z.strip() for z in members if z.strip()))
  if not group_key.strip() or len(ids)<2:raise ValueError('assignment_invalid_group')
  return AssignmentGroup(id,self.institution_id,self.id,group_key.strip(),ids,False,now)
 def ensure_score(self,score):
  if not 0<=score<=self.max_score:raise ValueError('assignment_invalid_score')
 def new_reopening(self,id,*,until,reason,student_account_id,group_key,granted_by,now):
  if until<=now or not reason.strip() or (student_account_id and group_key):raise ValueError('assignment_invalid_reopen')
  return ReopenGrant(id,self.institution_id,self.id,student_account_id,group_key,until,reason.strip(),granted_by,now)
 def ensure_results_publishable(self,expected_version,submissions,grades):
  self.ensure_version(expected_version)
  if not self.is_in_grading:raise ValueError('assignment_results_require_grading')
  if not submissions:raise ValueError('assignment_results_no_submissions')
  if any(g is None or g.final_score is None for g in grades):raise ValueError('assignment_results_incomplete_grading')
 def ensure_results_retractable(self,expected_version,reason):
  self.ensure_version(expected_version)
  if not self.has_published_results or not reason.strip():raise ValueError('assignment_invalid_result_retraction')
@dataclass(frozen=True,slots=True)
class RubricCriterion:
 id:str;institution_id:str;assignment_id:str;position:int;label:str;description:str;max_points:float;created_at:datetime
@dataclass(frozen=True,slots=True)
class Submission:
 id:str;institution_id:str;assignment_id:str;student_account_id:str;group_key:str|None;attempt_no:int;text_content:str;attachment_refs:tuple[str,...];state:SubmissionState;submitted_at:datetime|None;row_version:int;created_at:datetime;updated_at:datetime

 @staticmethod
 def ensure_attachment_size(payload,max_bytes):
  if not payload or len(payload)>max_bytes:raise ValueError('assignment_file_size_invalid')
 @staticmethod
 def ensure_attachment_type(content_type):
  if not content_type:raise ValueError('assignment_file_type_not_allowed')
 @staticmethod
 def ensure_attachment_is_file(storage_key):
  if not storage_key:raise ValueError('assignment_attachment_not_a_file')
 @property
 def is_late(self):return self.state==SubmissionState.LATE
 def ensure_has_text_answer(self):
  if not self.text_content.strip():raise ValueError('assignment_ai_needs_text_answer')
 def graded(self,now):
  return replace(self,state=SubmissionState.GRADED,row_version=self.row_version+1,updated_at=now)
@dataclass(frozen=True,slots=True)
class GradingDecision:
 id:str;institution_id:str;submission_id:str;proposed_score:float|None;final_score:float|None;feedback:str;criterion_scores:tuple[str,...];confidence:float|None;proposal_source:str;validated_by:str|None;created_at:datetime;updated_at:datetime

 @staticmethod
 def validated(new_id,previous,submission,final_score,feedback,validated_by,now):
  """The teacher's score wins; the proposal it came from stays traceable."""
  old=previous
  return GradingDecision(old.id if old else new_id,submission.institution_id,submission.id,old.proposed_score if old else None,float(final_score),
   feedback if feedback is not None else (old.feedback if old else ''),old.criterion_scores if old else (),old.confidence if old else None,
   old.proposal_source if old else 'human',validated_by,old.created_at if old else now,now)
@dataclass(frozen=True,slots=True)
class SimilarityFlag:
 id:str;institution_id:str;assignment_id:str;submission_a_id:str;submission_b_id:str;score:float;review_state:str;created_at:datetime

@dataclass(frozen=True,slots=True)
class AssignmentGroup:
 id:str;institution_id:str;assignment_id:str;group_key:str;member_account_ids:tuple[str,...];locked:bool;created_at:datetime
@dataclass(frozen=True,slots=True)
class AutoGradeItem:
 id:str;institution_id:str;assignment_id:str;kind:QuestionKind;prompt:str;expected_answer:str;points:float;tolerance:float|None;created_at:datetime

 def accepts(self,answer,symbolically_equal):
  """True or False, or None when only a person can judge the answer."""
  got=str(answer).strip()
  if self.kind in {QuestionKind.MCQ,QuestionKind.TRUE_FALSE}:return got.casefold()==self.expected_answer.strip().casefold()
  if self.kind==QuestionKind.NUMERIC:
   try:return math.isclose(float(got),float(self.expected_answer),abs_tol=self.tolerance or 1e-9,rel_tol=0)
   except ValueError:return False
  if self.kind==QuestionKind.SYMBOLIC:return symbolically_equal(got,self.expected_answer)
  return None
@dataclass(frozen=True,slots=True)
class ReopenGrant:
 id:str;institution_id:str;assignment_id:str;student_account_id:str|None;group_key:str|None;until:datetime;reason:str;granted_by:str;created_at:datetime

 def covers(self,student_account_id,group_key,now):
  return self.until>=now and (self.student_account_id==student_account_id or bool(self.group_key and self.group_key==group_key) or (not self.student_account_id and not self.group_key))
@dataclass(frozen=True,slots=True)
class StudentResult:
 assignment_id:str;submission_id:str;final_score:float;max_score:float;feedback:str;published:bool

def ensure_proposed_score_in_range(score,max_score):
 """An AI proposal outside the grading scale is refused, never clipped."""
 if not math.isfinite(score) or score<0 or score>max_score:raise ValueError('assignment_ai_score_out_of_range')
def proposal_confidence(value):
 """A number between 0 and 1, or unknown."""
 try:return None if value is None else max(0.0,min(1.0,float(value)))
 except (TypeError,ValueError):return None
def proposal_criteria(items,criteria_labels):
 """Keep only readable lines that name a criterion of the rubric, when there is one."""
 allowed=set(criteria_labels);rows=[]
 for item in items or ():
  if not isinstance(item,dict):continue
  label=str(item.get('label','')).strip()
  try:points=float(item.get('points'))
  except (TypeError,ValueError):continue
  if label and math.isfinite(points) and (not allowed or label in allowed):rows.append({'label':label[:120],'points':round(points,2)})
 return rows
def rank_grading_profiles(profiles):
 """Models that can reason come first, then the higher quality tier."""
 return sorted(profiles,key=lambda p:(p.supports('reasoning'),p.quality_tier),reverse=True)
