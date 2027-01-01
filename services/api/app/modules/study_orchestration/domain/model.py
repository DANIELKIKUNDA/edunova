from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from enum import StrEnum

HOURS_PER_DAY = 24
FIRST_WEEKEND_WEEKDAY = 5  # date.weekday(): Saturday

class PlanItemState(StrEnum): PLANNED='planned'; DONE='done'; SKIPPED='skipped'; SUPERSEDED='superseded'
class PlanSource(StrEnum): ADAPTIVE='adaptive'; EXAM='exam'; REVIEW='review'; ERROR='error'; MANUAL='manual'

@dataclass(frozen=True)
class PlannerPreferences:
    account_id:str; timezone:str='Africa/Lubumbashi'; daily_limit_minutes:int=120; session_max_minutes:int=45
    preferred_start_hour:int=18; preferred_end_hour:int=22; buffer_minutes:int=10; weekend_enabled:bool=True; row_version:int=1

    def ensure_version(self, expected_version):
        if expected_version!=self.row_version: raise ValueError('planner_version_conflict')

    def allows_day(self, day):
        return day.weekday()<FIRST_WEEKEND_WEEKDAY or self.weekend_enabled

    def study_window(self, day, tz):
        """Start and end of the study window; an end hour of 24 means the next midnight."""
        start=datetime.combine(day,time(self.preferred_start_hour),tz); end=datetime.combine(day,time(self.preferred_end_hour%HOURS_PER_DAY),tz)
        if self.preferred_end_hour==HOURS_PER_DAY: end=datetime.combine(day+timedelta(days=1),time(0),tz)
        return start,end

    def ensure_within_bounds(self):
        """Protects the student: bounded daily load, session length and study window."""
        if not 30<=self.daily_limit_minutes<=480 or not 10<=self.session_max_minutes<=120 or not 0<=self.preferred_start_hour<24 or not 1<=self.preferred_end_hour<=24 or self.preferred_start_hour>=self.preferred_end_hour: raise ValueError('invalid_planner_preferences')

@dataclass(frozen=True)
class BusyBlock:
    id:str; account_id:str; starts_at:datetime; ends_at:datetime; label:str; source:str='manual'

    @staticmethod
    def declare(id, account_id, starts_at, ends_at, label, source):
        if ends_at<=starts_at: raise ValueError('invalid_busy_block')
        return BusyBlock(id,account_id,starts_at,ends_at,label[:180],source)

@dataclass(frozen=True)
class StudyPlanItem:
    id:str; account_id:str; plan_date:date; starts_at:datetime; ends_at:datetime; course_id:str; chapter_id:str|None
    action:str; label:str; source:PlanSource; priority:int; reason:str; expected_outcome:str; state:PlanItemState=PlanItemState.PLANNED
    row_version:int=1
    @property
    def minutes(self): return max(0,int((self.ends_at-self.starts_at).total_seconds()//60))

    @property
    def is_planned(self): return self.state==PlanItemState.PLANNED

    def transitioned(self, state, expected_version):
        """Only a planned item can change state: the learner did it or skipped it."""
        if self.row_version!=expected_version: raise ValueError('planner_version_conflict')
        if not self.is_planned: raise ValueError('plan_item_not_planned')
        if state not in (PlanItemState.DONE,PlanItemState.SKIPPED): raise ValueError('invalid_transition')
        return replace(self,state=PlanItemState(state),row_version=self.row_version+1)

@dataclass(frozen=True)
class DailyPlan:
    plan_date:date; items:tuple[StudyPlanItem,...]; planned_minutes:int; capacity_minutes:int; overflow_minutes:int
    explanation:tuple[str,...]; generated_at:datetime; model_version:str='planner-v2'
