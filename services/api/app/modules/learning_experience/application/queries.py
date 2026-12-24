"""Read side of learning_experience: never writes."""
from __future__ import annotations
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4
from app.modules.learning_experience.domain.model import *


class LearningExperienceQueries:
 def __init__(self,repo,now,audit=None): self.repo=repo; self.now=now; self.audit=audit
 def home(self,a):
  now=self.now(); active=self.repo.active_session(a); d=self.repo.dashboard(a,now); d|={'active_session': active.id if active else None,'recent':[{'id':x.id,'course_id':x.course_id,'mode':x.mode.value,'state':x.state.value,'last_position':x.last_position,'updated_at':x.updated_at} for x in self.repo.recent_sessions(a,5)]}; return d
 def exam_plans(self,a): return self.repo.exam_plans(a)
 def recommendations(self,a):
  now=self.now(); out=[]
  for e in self.repo.due_errors(a,now,10): out.append(StudyRecommendation('error',100,'Revoir une erreur','Erreur arrivée à échéance',e.course_id,e.chapter_id))
  for c in self.repo.due_cards(a,now,10): out.append(StudyRecommendation('flashcard',80,'Réviser une flashcard','Répétition espacée arrivée à échéance',c.course_id,c.chapter_id))
  active=self.repo.active_session(a)
  if active: out.append(StudyRecommendation('resume',120,'Continuer la session','Une session est déjà ouverte',active.course_id,active.chapter_id))
  return tuple(sorted(out,key=lambda x:-x.priority))
 def unresolved_errors(self,account_id):
  return self.repo.unresolved_errors(account_id)
 def due_cards(self,account_id):
  return self.repo.due_cards(account_id,self.now())
