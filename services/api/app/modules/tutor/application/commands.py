"""Write side of tutor: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional
from dataclasses import replace
from uuid import uuid4
from app.modules.tutor.domain.model import *
from app.modules.tutor.domain.policies import next_move, validated_question


class TutorCommands:
    def __init__(self, unit_of_work, repo,now):self.unit_of_work=unit_of_work;self.repo=repo; self.now=now
    @transactional
    def start(self,account_id,course_id=None,target_concept_id=None,subject_domain='general',high_stakes=False):
        x=TutorSession(uuid4().hex,account_id,course_id,target_concept_id,subject_domain,high_stakes,TutorSessionState.ACTIVE,0,0,1,self.now(),self.now()); self.repo.save_session(x); return x
    @transactional
    def decide(self,session,question,evidence=(),prerequisites=(),source_count=0,wants_answer=False,mutation_id=None):
        session.ensure_active()
        if mutation_id:
            old=self.repo.turn_by_mutation(session.account_id,mutation_id)
            if old:return old
        q=validated_question(question)
        ev=tuple(evidence); d=next_move(session,ev,prerequisites,source_count,wants_answer)
        t=TutorTurn(uuid4().hex,session.id,session.account_id,q,d,tuple(f'{e.concept_id}:{e.mastery:.2f}:{e.error_count}' for e in ev),self.now(),mutation_id); self.repo.save_turn(t)
        updated=replace(session,hint_level=d.hint_level,turn_count=session.turn_count+1,row_version=session.row_version+1,updated_at=self.now());self.repo.save_session(updated);return t
    @transactional
    def close(self,account_id,session_id,expected_version):
        x=self.repo.session(account_id,session_id)
        if not x:raise ValueError('tutor_session_not_found')
        y=x.closed(expected_version,self.now());self.repo.save_session(y);return y
