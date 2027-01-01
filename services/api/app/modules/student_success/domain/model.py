from dataclasses import dataclass, replace
from datetime import date, datetime

CATEGORIES={'academic','attendance','engagement','wellbeing','other'}
SEVERITIES={'low','medium','high'}
TRANSITIONS={'open':{'in_progress','closed'},'in_progress':{'resolved','closed'},'resolved':{'closed','in_progress'},'closed':set()}
# Nobody has solved the difficulty yet.
NEEDS_CONTACT=('open','in_progress')

def closes_case(state):
 return state=='closed'

def follow_up_note(note):
 """Every decision on a case is justified by a note."""
 if not 5<=len(note.strip())<=2000:raise ValueError('success_note_required')
 return note.strip()

def _is_iso_date(value):
 try:date.fromisoformat(value)
 except ValueError:return False
 return True

@dataclass(frozen=True)
class SuccessCase:
 id:str
 institution_id:str
 student_id:str
 category:str
 severity:str
 description:str
 state:str
 assigned_to:str|None
 created_by:str
 created_at:datetime
 updated_at:datetime
 version:int
 source_kind:str|None=None
 source_key:str|None=None
 evidence_hash:str|None=None

 @staticmethod
 def open(id,institution_id,student_id,category,severity,description,created_by,now):
  if category not in CATEGORIES or severity not in SEVERITIES:raise ValueError('success_invalid_category_or_severity')
  if not 10<=len(description.strip())<=2000:raise ValueError('success_description_length')
  return SuccessCase(id,institution_id,student_id,category,severity,description.strip(),'open',None,created_by,now,now,1)
 def ensure_version(self,expected_version):
  if self.version!=expected_version:raise ValueError('success_case_concurrent_modification')
 def concerns(self,account_id):
  """Who raised it or was put in charge follows it, whatever class they teach."""
  return account_id in (self.assigned_to,self.created_by)
 def ensure_can_move_to(self,state):
  if state not in TRANSITIONS[self.state]:raise ValueError('success_invalid_transition')
 def ensure_closure_allowed(self,state,active_plan):
  if closes_case(state) and active_plan:raise ValueError('success_active_plan_blocks_case_closure')
 def moved_to(self,state,assigned_to,now):
  return replace(self,state=state,assigned_to=assigned_to if assigned_to is not None else self.assigned_to,version=self.version+1,updated_at=now)
 def ensure_accepts_plan(self,active_plan):
  """One active plan at a time, and none on a closed case."""
  if self.state=='closed':raise ValueError('success_closed_case_plan_forbidden')
  if active_plan:raise ValueError('success_active_plan_exists')

@dataclass(frozen=True)
class SuccessEvent:
 id:str
 case_id:str
 actor_id:str
 action:str
 note:str
 created_at:datetime

@dataclass(frozen=True)
class SuccessPlan:
 id:str
 case_id:str
 institution_id:str
 student_id:str
 objective:str
 state:str
 target_date:str|None
 created_by:str
 created_at:datetime
 updated_at:datetime
 version:int

 @staticmethod
 def start(id,case,institution_id,objective,target_date,created_by,now):
  if not 10<=len(objective.strip())<=2000:raise ValueError('success_objective_length')
  if target_date and not _is_iso_date(target_date):raise ValueError('success_invalid_target_date')
  return SuccessPlan(id,case.id,institution_id,case.student_id,objective.strip(),'active',target_date,created_by,now,now,1)
 def ensure_version(self,expected_version):
  if self.version!=expected_version:raise ValueError('success_plan_concurrent_modification')
 def complete(self,actions,note,now):
  """A plan closes only once no action is left pending."""
  if any(x.state=='pending' for x in actions):raise ValueError('success_plan_pending_actions')
  follow_up_note(note)
  return replace(self,state='completed',updated_at=now,version=self.version+1)

@dataclass(frozen=True)
class SuccessAction:
 id:str
 plan_id:str
 title:str
 assigned_to:str
 due_date:str|None
 state:str
 completion_note:str|None
 created_at:datetime
 completed_at:datetime|None
 version:int

 @staticmethod
 def plan(id,plan_id,title,assigned_to,due_date,now):
  if not 5<=len(title.strip())<=500:raise ValueError('success_action_title_length')
  if due_date and not _is_iso_date(due_date):raise ValueError('success_invalid_due_date')
  return SuccessAction(id,plan_id,title.strip(),assigned_to,due_date,'pending',None,now,None,1)
 def ensure_completable(self,expected_version):
  if self.version!=expected_version:raise ValueError('success_action_concurrent_modification')
  if self.state!='pending':raise ValueError('success_action_not_pending')
 def complete(self,note,now):
  return replace(self,state='completed',completion_note=follow_up_note(note),completed_at=now,version=self.version+1)

@dataclass(frozen=True)
class SuccessAssessment:
 id:str
 plan_id:str
 case_id:str
 institution_id:str
 student_id:str
 failed_results:int
 published_results:int
 attendance_records:int
 attendance_rate:float|None
 outcome:str
 evidence_hash:str
 assessed_by:str
 created_at:datetime
