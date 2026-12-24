"""Read side of remediation: never writes."""
from __future__ import annotations
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4
from app.modules.remediation.domain.model import *
from app.modules.remediation.domain.diagnosis import (
 DASHBOARD_EVENT_WINDOW,DASHBOARD_MISCONCEPTION_LIMIT,DASHBOARD_PATH_LIMIT,DASHBOARD_PRIORITY_COUNT,STRATEGY_HISTORY_WINDOW,
 accuracy_percent,decide_tutoring,root_cause_of)


class RemediationQueries:
 def __init__(self,repo,learning,adaptive,now,audit=None): self.repo=repo;self.learning=learning;self.adaptive=adaptive;self.now=now;self.audit=audit
 def root_cause(self,p,errors,accuracy):return root_cause_of(p,errors,accuracy)
 def tutor_decision(self,a,misconception_id):
  m=self.repo.misconception(a,misconception_id)
  if not m:raise ValueError('misconception_not_found')
  # Past outcomes let the domain prefer a strategy that already worked for this learner.
  return decide_tutoring(m,self.repo.events(a,STRATEGY_HISTORY_WINDOW) if hasattr(self.repo,'events') else ())
 def baseline(self,a,c,ch):
  p=self.learning.progress(a,c,ch);return accuracy_percent(p) if p else None
 def dashboard(self,a):
  items=self.repo.open_misconceptions(a,DASHBOARD_MISCONCEPTION_LIMIT);paths=self.repo.active_paths(a,DASHBOARD_PATH_LIMIT);events=self.repo.events(a,DASHBOARD_EVENT_WINDOW) if hasattr(self.repo,'events') else ()
  verified=[e for e in events if e.kind==RemediationEventType.VERIFIED];gains=[e.payload.get('gain',0) for e in verified]
  return {'open_misconceptions':len(items),'high_severity':sum(x.is_high_severity for x in items),'active_paths':len(paths),'relapses':sum(x.state==MisconceptionState.RELAPSED for x in items),'priority':items[:DASHBOARD_PRIORITY_COUNT],'paths':paths,'longitudinal':{'verified_cycles':len(verified),'average_gain':round(sum(gains)/len(gains),1) if gains else None,'retention_checks':sum(e.kind==RemediationEventType.RETENTION_CHECKED for e in events),'relapse_events':sum(e.kind==RemediationEventType.RELAPSED for e in events)}}
