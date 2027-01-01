"""Write side of student success: each command is one transaction."""
from uuid import uuid4
from hashlib import sha256
import json
from app.modules.access_control.application.contracts import Permission as P, may
from app.modules.student_success.domain.model import SuccessCase,SuccessEvent,SuccessPlan,SuccessAction,SuccessAssessment,follow_up_note,closes_case
from app.modules.student_success.domain.policies import attendance_summary,detect_signals,reassessment_outcome
from app.modules.student_success.application.ports import CampusAccess
from app.modules.student_success.application.queries import StudentSuccessQueries
from app.shared.application.ports.unit_of_work import transactional


class StudentSuccessCommands:
 def __init__(self, queries: StudentSuccessQueries, unit_of_work, repo, campus: CampusAccess, student_repo, now):
  self.queries = queries
  self.unit_of_work = unit_of_work
  self.repo=repo;self.campus=campus;self.students=student_repo;self.now=now
 @transactional
 def create(self,a,i,sid,category,severity,description):
  self.queries._staff(a,i,P.SUCCESS_OPEN,sid);self.queries._student(i,sid)
  n=self.now();c=SuccessCase.open(uuid4().hex,i,sid,category,severity,description,a,n)
  self.repo.save_with_event(c,SuccessEvent(uuid4().hex,c.id,a,'created','',n));return c
 @transactional
 def transition(self,a,i,cid,state,expected_version,note,assigned_to=None):
  c=self.queries.get(a,i,cid);self.queries._staff(a,i,P.SUCCESS_TRANSITION,c.student_id,c)
  c.ensure_version(expected_version)
  c.ensure_can_move_to(state)
  c.ensure_closure_allowed(state,self.repo.active_plan(cid) if closes_case(state) else None)
  note=follow_up_note(note)
  if assigned_to is not None:self.queries._staff(assigned_to,i,P.SUCCESS_VIEW)
  n=self.now();new=c.moved_to(state,assigned_to,n)
  self.repo.save_with_event(new,SuccessEvent(uuid4().hex,c.id,a,state,note,n),expected_version);return new
 @transactional
 def scan(self,a,i,sid):
  self.queries._staff(a,i,P.SUCCESS_SCAN,sid);stu=self.queries._student(i,sid)
  results,attendance=self.repo.evidence(i,sid,stu.account_id)
  failed=[r for r in results if not r.passed]
  total,_,rate=attendance_summary(attendance)
  rules=detect_signals(failed,attendance,total,rate)
  created=[];existing=[]
  for category,severity,kind,desc,evidence in rules:
   payload=json.dumps(sorted(evidence),separators=(',',':'));digest=sha256(payload.encode()).hexdigest();key=f'{sid}:{kind}:{digest}'
   old=self.repo.by_source(i,key)
   if old:existing.append(old);continue
   n=self.now();c=SuccessCase(uuid4().hex,i,sid,category,severity,desc,'open',None,a,n,n,1,'deterministic_rule',key,digest)
   self.repo.save_with_event(c,SuccessEvent(uuid4().hex,c.id,a,'auto_detected',f'Deterministic rule {kind}; no predictive model or diagnosis.',n));created.append(c)
  return {'student_id':sid,'published_results':len(results),'failed_results':len(failed),'attendance_records':total,'attendance_rate':rate,'created':tuple(created),'existing':tuple(existing),'method':'deterministic_rules_v1','predictive_model':False}
 @transactional
 def create_plan(self,a,i,cid,objective,target_date=None):
  c=self.queries.get(a,i,cid);self.queries._staff(a,i,P.SUCCESS_PLAN,c.student_id,c)
  c.ensure_accepts_plan(self.repo.active_plan(cid))
  n=self.now();p=SuccessPlan.start(uuid4().hex,c,i,objective,target_date,a,n)
  self.repo.save_plan_with_event(p,SuccessEvent(uuid4().hex,cid,a,'plan_created',p.objective,n));return p
 @transactional
 def add_action(self,a,i,cid,title,assigned_to,due_date=None):
  p=self.queries.get_plan(a,i,cid);self.queries._staff(a,i,P.SUCCESS_ACTIONS,p.student_id,self.repo.get(cid));self.queries._staff(assigned_to,i,P.SUCCESS_VIEW)
  n=self.now();x=SuccessAction.plan(uuid4().hex,p.id,title,assigned_to,due_date,n)
  self.repo.add_action_with_event(x,SuccessEvent(uuid4().hex,cid,a,'action_added',x.title,n));return x
 @transactional
 def complete_action(self,a,i,cid,aid,expected_version,note):
  p=self.queries.get_plan(a,i,cid);self.queries._staff(a,i,P.SUCCESS_ACTIONS,p.student_id,self.repo.get(cid));x=self.repo.get_action(aid)
  if not x or x.plan_id!=p.id:raise ValueError('success_action_not_found')
  x.ensure_completable(expected_version)
  if a!=x.assigned_to and not may(self.queries._member(a,i),P.SUCCESS_SUPERVISE,lambda:self.queries._student(i,p.student_id).program_unit_id):raise PermissionError('success_action_completion_forbidden')
  n=self.now();new=x.complete(note,n)
  self.repo.save_action_with_event(new,SuccessEvent(uuid4().hex,cid,a,'action_completed',new.completion_note,n),expected_version);return new
 @transactional
 def reassess_plan(self,a,i,cid):
  p=self.queries.get_plan(a,i,cid);self.queries._staff(a,i,P.SUCCESS_PLAN,p.student_id,self.repo.get(cid));stu=self.queries._student(i,p.student_id)
  results,attendance=self.repo.evidence(i,p.student_id,stu.account_id)
  failed=sum(not r.passed for r in results);total,_,rate=attendance_summary(attendance)
  evidence=[getattr(r,'evidence_hash','') for r in results]+[f'{r.attendance_session_id}:{r.status}' for r in attendance]
  digest=sha256(json.dumps(sorted(evidence),separators=(',',':')).encode()).hexdigest()
  outcome=reassessment_outcome(self.repo.assessments(p.id),results,failed,total,rate)
  n=self.now();x=SuccessAssessment(uuid4().hex,p.id,cid,i,p.student_id,failed,len(results),total,rate,outcome,digest,a,n)
  self.repo.add_assessment_with_event(x,SuccessEvent(uuid4().hex,cid,a,'plan_reassessed',f'Outcome {outcome}; deterministic evidence comparison.',n));return x
 @transactional
 def close_plan(self,a,i,cid,expected_version,note):
  p=self.queries.get_plan(a,i,cid);self.queries._staff(a,i,P.SUCCESS_PLAN,p.student_id,self.repo.get(cid))
  p.ensure_version(expected_version)
  n=self.now();new=p.complete(self.repo.actions(p.id),note,n)
  self.repo.save_plan_with_event(new,SuccessEvent(uuid4().hex,cid,a,'plan_completed',note.strip(),n),expected_version);return new
