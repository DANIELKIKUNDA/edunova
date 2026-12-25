"""Write side of remediation: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional
from dataclasses import replace
from uuid import uuid4
from app.modules.remediation.domain.model import *
from app.modules.remediation.domain.policies import ensure_current_path
from app.modules.remediation.domain.diagnosis import (
 DIAGNOSIS_ERROR_WINDOW,accuracy_percent,bloom_gap_for,diagnosis_confidence,is_worth_diagnosing,misconception_label,remediation_steps,severity_of)


class RemediationCommands:
 def __init__(self, queries, unit_of_work, repo,learning,adaptive,now,audit=None):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo;self.learning=learning;self.adaptive=adaptive;self.now=now;self.audit=audit
 def _emit(self,a,kind,path=None,mis=None,payload=None,mutation_id=None):
  if hasattr(self.repo,'save_event'):
   self.repo.save_event(RemediationEvent(uuid4().hex,a,path,mis,kind,self.now(),payload or {},mutation_id))
 @transactional
 def diagnose(self,a):
  now=self.now();progress=self.learning.all_progress(a);errors=self.learning.unresolved_errors(a,DIAGNOSIS_ERROR_WINDOW);out=[]
  for p in progress:
   es=[e for e in errors if e.course_id==p.course_id and e.chapter_id==p.chapter_id];accuracy=accuracy_percent(p)
   severity=severity_of(len(es),accuracy,p.assessment_attempts)
   if not is_worth_diagnosing(severity):continue
   bloom=bloom_gap_for(p.practice_attempts,accuracy)
   ev=tuple(([f'errors={len(es)}'] if es else [])+([f'accuracy={accuracy}'] if accuracy is not None else [])+[f'assessments={p.assessment_attempts}',f'practice={p.practice_attempts}'])
   confidence=diagnosis_confidence(p.total_answers,len(es),p.assessment_attempts);concept=p.chapter_id or '__course__';cause=self.queries.root_cause(p,es,accuracy)
   label=misconception_label(cause);hyp=f'{cause.value}: {len(es)} erreur(s), précision {accuracy if accuracy is not None else "inconnue"}%.'
   old=self.repo.find_open(a,p.course_id,p.chapter_id,concept)
   x=replace(old,label=label,evidence=ev,bloom_gap=bloom,severity=severity,confidence=confidence,root_cause=cause,hypothesis=hyp,updated_at=now,row_version=old.row_version+1) if old else Misconception(uuid4().hex,a,p.course_id,p.chapter_id,concept,label,ev,bloom,severity,confidence,MisconceptionState.OPEN,now,now,root_cause=cause,hypothesis=hyp)
   self.repo.save_misconception(x);out.append(x)
  for x in out:self._emit(a,RemediationEventType.DIAGNOSED,mis=x.id,payload={'severity':x.severity,'confidence':x.confidence,'root_cause':x.root_cause.value})
  return tuple(sorted(out,key=lambda x:(-x.severity,-x.confidence)))
 @transactional
 def create_path(self,a,misconception_id):
  m=self.repo.misconception(a,misconception_id)
  if not m:raise ValueError('misconception_not_found')
  existing=self.repo.active_path(a,misconception_id)
  if existing:return existing
  d=self.queries.tutor_decision(a,m.id);steps=remediation_steps(m.bloom_gap,d.intervention)
  baseline=self.queries.baseline(a,m.course_id,m.chapter_id);now=self.now();x=RemediationPath(uuid4().hex,a,m.id,m.course_id,m.chapter_id,steps,0,'active',baseline,None,now,now,difficulty_level=d.difficulty_level);self.repo.save_path(x);self._emit(a,RemediationEventType.PATH_CREATED,path=x.id,mis=m.id,payload={'baseline':baseline,'intervention':d.intervention.value});return x
 @transactional
 def advance(self,a,path_id,expected_version):
  x=self.repo.path(a,path_id)
  if not x:raise ValueError('remediation_path_not_found')
  y=x.advanced(expected_version,self.now());self.repo.save_path(y);return y
 @transactional
 def record_practice(self,a,path_id,score,used_hints,expected_version,transfer=False,mutation_id=None):
  RemediationPath.ensure_valid_practice_result(score,used_hints)
  x=self.repo.path(a,path_id)
  if not x:raise ValueError('remediation_path_not_found')
  if mutation_id and x.last_mutation_id==mutation_id:return x
  x.ensure_version(expected_version)
  y,success=x.practised(score,used_hints,transfer,mutation_id,self.now());self.repo.save_path(y);m=self.repo.misconception(a,x.misconception_id);d=self.queries.tutor_decision(a,m.id) if m else None;self._emit(a,RemediationEventType.PRACTICE_RECORDED,path=x.id,mis=x.misconception_id,mutation_id=mutation_id,payload={'score':score,'success':success,'transfer':transfer,'hints':used_hints,'root_cause':m.root_cause.value if m else None,'intervention':d.intervention.value if d else None});return y
 @transactional
 def verify(self,a,path_id,score,expected_version):
  RemediationPath.ensure_valid_verification_score(score)
  x=self.repo.path(a,path_id)
  ensure_current_path(x,expected_version)
  y,result=x.verified(score,self.now());self.repo.save_path(y);m=self.repo.misconception(a,x.misconception_id)
  if m:self.repo.save_misconception(m.after_verification(result.resolved,self.now()))
  self._emit(a,RemediationEventType.VERIFIED,path=x.id,mis=x.misconception_id,payload={'baseline':result.baseline_score,'score':score,'gain':result.gain,'resolved':result.resolved,'transfer_verified':result.transfer_verified})
  return result
 @transactional
 def retention_check(self,a,path_id,score,expected_version):
  x=self.repo.path(a,path_id)
  ensure_current_path(x,expected_version)
  x.ensure_retention_due(self.now())
  relapse=x.is_relapse(score);m=self.repo.misconception(a,x.misconception_id)
  if relapse and m:self.repo.save_misconception(m.relapsed(self.now()))
  self._emit(a,RemediationEventType.RELAPSED if relapse else RemediationEventType.RETENTION_CHECKED,path=x.id,mis=x.misconception_id,payload={'score':score,'retained':not relapse})
  y=x.after_retention(relapse,self.now());self.repo.save_path(y);return {'retained':not relapse,'next_action':'reopen_remediation' if relapse else 'spaced_review_21d'}
