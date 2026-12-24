from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

# A practice attempt succeeds from this score, with at most one hint.
PRACTICE_SUCCESS_SCORE=75

class MisconceptionState(StrEnum): OPEN="open"; IMPROVING="improving"; RESOLVED="resolved"; RELAPSED="relapsed"
class RemediationStepType(StrEnum): DIAGNOSE="diagnose"; EXPLAIN="explain"; WORKED_EXAMPLE="worked_example"; PRACTICE="practice"; TRANSFER="transfer"; REASSESS="reassess"; SPACED_REVIEW="spaced_review"
class RootCause(StrEnum): KNOWLEDGE_GAP="knowledge_gap"; MISCONCEPTION="misconception"; PROCEDURAL="procedural"; TRANSFER="transfer"; RETRIEVAL="retrieval"; CARELESSNESS="carelessness"; INSUFFICIENT_EVIDENCE="insufficient_evidence"
class TutorIntervention(StrEnum): RETRIEVAL="retrieval"; CONCEPT_REBUILD="concept_rebuild"; CONTRAST_CASES="contrast_cases"; WORKED_EXAMPLE="worked_example"; FADING="fading"; TRANSFER="transfer"; REFLECTION="reflection"
class RemediationEventType(StrEnum): DIAGNOSED="diagnosed"; PATH_CREATED="path_created"; PRACTICE_RECORDED="practice_recorded"; VERIFIED="verified"; RETENTION_CHECKED="retention_checked"; RELAPSED="relapsed"
@dataclass(frozen=True)
class Misconception:
 id:str; account_id:str; course_id:str; chapter_id:str|None; concept_id:str; label:str; evidence:tuple[str,...]; bloom_gap:str; severity:int; confidence:int; state:MisconceptionState; created_at:datetime; updated_at:datetime; row_version:int=1; root_cause:RootCause=RootCause.INSUFFICIENT_EVIDENCE; hypothesis:str=""; counter_evidence:tuple[str,...]=(); relapse_count:int=0

 @property
 def is_high_severity(self):return self.severity>=60
 @property
 def is_relapsed(self):return self.state==MisconceptionState.RELAPSED
 def after_verification(self,resolved,now):
  return replace(self,state=MisconceptionState.RESOLVED if resolved else MisconceptionState.IMPROVING,updated_at=now,row_version=self.row_version+1)
 def relapsed(self,now):
  return replace(self,state=MisconceptionState.RELAPSED,relapse_count=self.relapse_count+1,updated_at=now,row_version=self.row_version+1)
@dataclass(frozen=True)
class RemediationStep:
 order:int; kind:RemediationStepType; title:str; instruction:str; minutes:int; bloom_target:str; success_criterion:str; intervention:TutorIntervention=TutorIntervention.CONCEPT_REBUILD; hint_policy:str="progressive"; source_required:bool=True
@dataclass(frozen=True)
class RemediationPath:
 id:str; account_id:str; misconception_id:str; course_id:str; chapter_id:str|None; steps:tuple[RemediationStep,...]; current_step:int; status:str; baseline_score:int|None; verification_score:int|None; created_at:datetime; updated_at:datetime; row_version:int=1; model_version:str="remediation-v2"; difficulty_level:int=2; consecutive_successes:int=0; consecutive_failures:int=0; last_transfer_score:int|None=None; next_review_at:datetime|None=None; last_mutation_id:str|None=None; total_practice_attempts:int=0; successful_practice_attempts:int=0; cumulative_gain:int=0

 @staticmethod
 def ensure_valid_practice_result(score,used_hints):
  if not 0<=score<=100 or used_hints<0:raise ValueError('invalid_practice_result')
 @staticmethod
 def ensure_valid_verification_score(score):
  if not 0<=score<=100:raise ValueError('invalid_verification_score')
 def ensure_version(self,expected_version):
  if self.row_version!=expected_version:raise ValueError('remediation_version_conflict')
 def advanced(self,expected_version,now):
  self.ensure_version(expected_version)
  if self.status!='active':raise ValueError('remediation_path_closed')
  return replace(self,current_step=min(len(self.steps)-1,self.current_step+1),updated_at=now,row_version=self.row_version+1)
 def practised(self,score,used_hints,transfer,mutation_id,now):
  """Two successes in a row raise the difficulty, two failures lower it."""
  success=score>=PRACTICE_SUCCESS_SCORE and used_hints<=1;succ=self.consecutive_successes+1 if success else 0;fail=0 if success else self.consecutive_failures+1;level=self.difficulty_level
  if succ>=2:level=min(5,level+1)
  elif fail>=2:level=max(1,level-1)
  y=replace(self,difficulty_level=level,consecutive_successes=succ,consecutive_failures=fail,last_transfer_score=score if transfer else self.last_transfer_score,last_mutation_id=mutation_id,total_practice_attempts=self.total_practice_attempts+1,successful_practice_attempts=self.successful_practice_attempts+(1 if success else 0),updated_at=now,row_version=self.row_version+1)
  return y,success
 def verified(self,score,now):
  """Resolved only with a passing score, a proven transfer and a real gain."""
  base=self.baseline_score if self.baseline_score is not None else score;gain=score-base;transfer_ok=self.last_transfer_score is not None and self.last_transfer_score>=75;resolved=score>=75 and transfer_ok and (self.baseline_score is None or gain>=10 or base>=75);status='completed' if resolved else 'active';review=now+timedelta(days=7) if resolved else None
  y=replace(self,verification_score=score,status=status,next_review_at=review,cumulative_gain=self.cumulative_gain+gain,updated_at=now,row_version=self.row_version+1)
  return y,VerificationResult(self.id,base,score,gain,resolved,'spaced_review' if resolved else 'targeted_practice',transfer_ok,resolved)
 @staticmethod
 def is_relapse(score):
  """A retention check below this score reopens the path."""
  return score<70
 def ensure_retention_due(self,now):
  """An early check would not measure what is still remembered after the delay."""
  if self.status!='completed' or (self.next_review_at is not None and now<self.next_review_at):raise ValueError('retention_not_due')
 def after_retention(self,relapse,now):
  return replace(self,status='active' if relapse else 'retained',next_review_at=now+timedelta(days=21) if not relapse else None,updated_at=now,row_version=self.row_version+1)
@dataclass(frozen=True)
class DiagnosticSignal:
 course_id:str; chapter_id:str|None; concept_id:str; label:str; bloom_gap:str; score:int; evidence:tuple[str,...]; confidence:int
@dataclass(frozen=True)
class VerificationResult:
 path_id:str; baseline_score:int; verification_score:int; gain:int; resolved:bool; next_action:str; transfer_verified:bool=False; retention_due:bool=False
@dataclass(frozen=True)
class TutorDecision:
 intervention:TutorIntervention; difficulty_level:int; bloom_target:str; rationale:tuple[str,...]; max_hints:int; require_transfer:bool=True

@dataclass(frozen=True)
class RemediationEvent:
 id:str; account_id:str; path_id:str|None; misconception_id:str|None; kind:RemediationEventType; occurred_at:datetime; payload:dict; mutation_id:str|None=None
@dataclass(frozen=True)
class InterventionOutcome:
 intervention:TutorIntervention; attempts:int; successes:int; avg_gain:float
