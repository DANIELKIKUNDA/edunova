"""Write side of study_orchestration: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional
from dataclasses import replace
from datetime import datetime,time,timedelta,UTC
from uuid import uuid4
from zoneinfo import ZoneInfo
from app.modules.study_orchestration.domain.model import *
from app.modules.study_orchestration.domain.planning import build_day_plan, kept_day_plan, replan_horizon, rest_day_plan


class StudyPlannerCommands:
 def __init__(self, queries, unit_of_work, repo,adaptive,learning,now,audit=None):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo;self.adaptive=adaptive;self.learning=learning;self.now=now;self.audit=audit
 @transactional
 def update_preferences(self,a,**kw):
  old=self.repo.preferences(a); rv=kw.pop('row_version',old.row_version)
  old.ensure_version(rv)
  x=replace(old,**kw,row_version=old.row_version+1)
  x.ensure_within_bounds()
  self.repo.save_preferences(x);return x
 @transactional
 def add_busy(self,a,starts_at,ends_at,label,source='manual'):
  x=BusyBlock.declare(uuid4().hex,a,starts_at,ends_at,label,source);self.repo.save_busy(x);return x
 @transactional
 def generate_day(self,a,d,force=False):
  p=self.repo.preferences(a); now=self.now(); tz=ZoneInfo(p.timezone)
  if not p.allows_day(d):return rest_day_plan(d,now)
  day0=datetime.combine(d,time(0),tz); day1=day0+timedelta(days=1); busy=self.repo.busy_blocks(a,day0,day1); slots=self.queries.slots(p,d,busy)
  existing=() if force else self.repo.items_for_day(a,d)
  if existing:return kept_day_plan(d,p,slots,existing,now)
  profile=self.adaptive.profile(a)
  plan=build_day_plan(account_id=a,day=d,tz=tz,preferences=p,busy=busy,slots=slots,decisions=profile.decisions,new_id=lambda:uuid4().hex,now=now)
  self.repo.replace_planned_day(a,d,list(plan.items))
  return plan
 @transactional
 def transition(self,a,id,state,row_version):
  x=self.repo.item(a,id)
  if not x:raise ValueError('plan_item_not_found')
  y=x.transitioned(state,row_version);self.repo.save_item(y);return y
 @transactional
 def replan_from_today(self,a,days=7):
  now=self.now();p=self.repo.preferences(a);local=now.astimezone(ZoneInfo(p.timezone)).date();return tuple(self.generate_day(a,local+timedelta(days=i),True) for i in range(replan_horizon(days)))
