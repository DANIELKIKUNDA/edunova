"""Write side of learning_experience: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4
from app.modules.learning_experience.domain.model import *


class LearningExperienceCommands:
 def __init__(self, queries, unit_of_work, repo,now,audit=None):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo; self.now=now; self.audit=audit
 @transactional
 def start(self,a,course,chapter,mode,objective=None):
  old=self.repo.active_session(a)
  x=StudySession.start(uuid4().hex,a,course,chapter,mode,objective,self.now(),current=old); self.repo.save_session(x); self._audit(a,'study.started',x.id,{'mode':mode.value}); return x
 @transactional
 def mutate(self,a,id,action,*,active_seconds=0,last_position=None,expected_version=None):
  x=self.repo.session(id)
  if not x or x.account_id!=a: raise LookupError('session_not_found')
  x.ensure_version(expected_version)
  y=x.apply(action,self.now(),active_seconds=active_seconds,last_position=last_position); self.repo.save_session(y); self._audit(a,'study.'+action,id); return y
 @transactional
 def record_progress(self,a,course,chapter,stage,completion_ratio,correct=0,total=0):
  LearningProgress.ensure_valid_signal(completion_ratio,correct,total)
  now=self.now(); old=self.repo.progress(a,course,chapter)
  if old:
   final=old.promote(stage); x=replace(old,stage=final,completion_ratio=max(old.completion_ratio,completion_ratio),practice_attempts=old.practice_attempts+(1 if stage==MasteryStage.PRACTICED else 0),assessment_attempts=old.assessment_attempts+(1 if stage in {MasteryStage.ASSESSED,MasteryStage.MASTERED} else 0),correct_answers=old.correct_answers+correct,total_answers=old.total_answers+total,updated_at=now)
  else:x=LearningProgress(a,course,chapter,stage,completion_ratio,1 if stage==MasteryStage.PRACTICED else 0,1 if stage in {MasteryStage.ASSESSED,MasteryStage.MASTERED} else 0,correct,total,now)
  self.repo.save_progress(x); return x
 @transactional
 def add_error(self,a,course,chapter,source_type,source_id,prompt,correct_answer=None):
  now=self.now(); x=ErrorItem(uuid4().hex,a,course,chapter,source_type,source_id,prompt,correct_answer,1,False,now+timedelta(days=1),now,now); self.repo.save_error(x); return x
 @transactional
 def review(self,a,card_id,course,chapter,quality):
  x=next_spaced_review(self.repo.review_card(a,card_id),quality=quality,now=self.now(),account_id=a,card_id=card_id,course_id=course,chapter_id=chapter); self.repo.save_review_card(x); return x
 @transactional
 def review_error(self,a,error_id,*,correct:bool):
  x=self.repo.error(a,error_id)
  if not x: raise LookupError('error_not_found')
  now=self.now(); attempts=x.attempts+1
  if correct:
   y=replace(x,attempts=attempts,resolved=True,next_review_at=None,updated_at=now)
  else:
   delay=min(14,2**min(attempts-1,3)); y=replace(x,attempts=attempts,resolved=False,next_review_at=now+timedelta(days=delay),updated_at=now)
  self.repo.save_error(y); self._audit(a,'error.reviewed',error_id,{'correct':correct,'resolved':y.resolved}); return y
 @transactional
 def create_exam_plan(self,a,title,exam_at,daily_minutes,course_ids):
  now=self.now()
  x=ExamPlan.schedule(uuid4().hex,a,title,exam_at,daily_minutes,course_ids,now); self.repo.save_exam_plan(x); self._audit(a,'exam_plan.created',x.id,{'courses':len(x.course_ids)}); return x
 def _audit(self,actor,action,target,payload=None):
  if self.audit:
   self.audit.record(actor_id=actor,action=action,target_type='learning',target_id=target,metadata=payload or {})
