"""Read side of remediation: never writes."""
from __future__ import annotations
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4
from app.modules.remediation.domain.model import *


class RemediationQueries:
 def __init__(self,repo,learning,adaptive,now,audit=None): self.repo=repo;self.learning=learning;self.adaptive=adaptive;self.now=now;self.audit=audit
 def root_cause(self,p,errors,accuracy):
  if p.total_answers<3:return RootCause.INSUFFICIENT_EVIDENCE
  if len(errors)>=3 and accuracy is not None and accuracy<65:return RootCause.MISCONCEPTION
  if p.practice_attempts==0:return RootCause.RETRIEVAL
  if accuracy is not None and accuracy<55:return RootCause.PROCEDURAL
  if p.assessment_attempts and accuracy is not None and accuracy<70:return RootCause.TRANSFER
  return RootCause.KNOWLEDGE_GAP
 def tutor_decision(self,a,misconception_id):
  m=self.repo.misconception(a,misconception_id)
  if not m:raise ValueError('misconception_not_found')
  mapping={RootCause.MISCONCEPTION:TutorIntervention.CONTRAST_CASES,RootCause.PROCEDURAL:TutorIntervention.WORKED_EXAMPLE,RootCause.TRANSFER:TutorIntervention.TRANSFER,RootCause.RETRIEVAL:TutorIntervention.RETRIEVAL,RootCause.KNOWLEDGE_GAP:TutorIntervention.CONCEPT_REBUILD,RootCause.CARELESSNESS:TutorIntervention.REFLECTION,RootCause.INSUFFICIENT_EVIDENCE:TutorIntervention.RETRIEVAL}
  level=1 if m.confidence<55 else 2 if m.severity<70 else 3;intervention=mapping[m.root_cause];r=(f'cause={m.root_cause.value}',f'severity={m.severity}',f'confidence={m.confidence}',f'bloom_gap={m.bloom_gap}')
  # Prefer a previously successful strategy for this learner/cause when enough longitudinal evidence exists.
  if hasattr(self.repo,'events'):
   hist=self.repo.events(a,200);scores={}
   for e in hist:
    if e.kind==RemediationEventType.PRACTICE_RECORDED and e.payload.get('root_cause')==m.root_cause.value:
     iv=e.payload.get('intervention'); ok=e.payload.get('success',False); scores.setdefault(iv,[0,0]);scores[iv][0]+=1;scores[iv][1]+=1 if ok else 0
   proven=[(ok/n,iv,n) for iv,(n,ok) in scores.items() if n>=3]
   if proven:
    rate,iv,n=max(proven)
    if rate>=.67: intervention=TutorIntervention(iv);r=r+(f'personal_history={n}',f'personal_success_rate={rate:.2f}')
  return TutorDecision(intervention,level,m.bloom_gap,r,3 if level==1 else 2,True)
 def baseline(self,a,c,ch):
  p=self.learning.progress(a,c,ch);return round(p.accuracy*100) if p and p.total_answers else None
 def dashboard(self,a):
  items=self.repo.open_misconceptions(a,50);paths=self.repo.active_paths(a,20);events=self.repo.events(a,500) if hasattr(self.repo,'events') else ()
  verified=[e for e in events if e.kind==RemediationEventType.VERIFIED];gains=[e.payload.get('gain',0) for e in verified]
  return {'open_misconceptions':len(items),'high_severity':sum(x.severity>=60 for x in items),'active_paths':len(paths),'relapses':sum(x.state==MisconceptionState.RELAPSED for x in items),'priority':items[:5],'paths':paths,'longitudinal':{'verified_cycles':len(verified),'average_gain':round(sum(gains)/len(gains),1) if gains else None,'retention_checks':sum(e.kind==RemediationEventType.RETENTION_CHECKED for e in events),'relapse_events':sum(e.kind==RemediationEventType.RELAPSED for e in events)}}
