"""Read side of study_orchestration: never writes."""
from __future__ import annotations
from dataclasses import replace
from datetime import datetime,time,timedelta,UTC
from uuid import uuid4
from zoneinfo import ZoneInfo
from app.modules.study_orchestration.domain.model import *


class StudyPlannerQueries:
 def __init__(self,repo,adaptive,learning,now,audit=None):self.repo=repo;self.adaptive=adaptive;self.learning=learning;self.now=now;self.audit=audit
 def preferences(self,a):return self.repo.preferences(a)
 def slots(self,p,d,busy):
  tz=ZoneInfo(p.timezone); start=datetime.combine(d,time(p.preferred_start_hour),tz); end=datetime.combine(d,time(p.preferred_end_hour%24),tz)
  if p.preferred_end_hour==24:end=datetime.combine(d+timedelta(days=1),time(0),tz)
  blocks=sorted([(max(start,b.starts_at.astimezone(tz)),min(end,b.ends_at.astimezone(tz))) for b in busy if b.ends_at.astimezone(tz)>start and b.starts_at.astimezone(tz)<end])
  slots=[];cur=start
  for bs,be in blocks:
   if bs>cur:slots.append((cur,bs))
   cur=max(cur,be)
  if cur<end:slots.append((cur,end))
  return slots
 def day(self,a,d):
  p=self.repo.preferences(a);items=self.repo.items_for_day(a,d);return {'date':d,'items':items,'planned_minutes':sum(x.minutes for x in items if x.state==PlanItemState.PLANNED),'daily_limit_minutes':p.daily_limit_minutes}
