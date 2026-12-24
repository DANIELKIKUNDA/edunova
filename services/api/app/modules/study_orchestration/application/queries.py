"""Read side of study_orchestration: never writes."""
from __future__ import annotations
from dataclasses import replace
from datetime import datetime,time,timedelta,UTC
from uuid import uuid4
from zoneinfo import ZoneInfo
from app.modules.study_orchestration.domain.model import *
from app.modules.study_orchestration.domain.planning import free_slots


class StudyPlannerQueries:
 def __init__(self,repo,adaptive,learning,now,audit=None):self.repo=repo;self.adaptive=adaptive;self.learning=learning;self.now=now;self.audit=audit
 def preferences(self,a):return self.repo.preferences(a)
 def slots(self,p,d,busy):
  return free_slots(p,d,busy,ZoneInfo(p.timezone))
 def day(self,a,d):
  p=self.repo.preferences(a);items=self.repo.items_for_day(a,d);return {'date':d,'items':items,'planned_minutes':sum(x.minutes for x in items if x.state==PlanItemState.PLANNED),'daily_limit_minutes':p.daily_limit_minutes}
