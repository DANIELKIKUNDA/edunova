"""Write side of the jury: every method is one transaction."""
from hashlib import sha256
import json
from uuid import uuid4
from app.modules.access_control.application.contracts import Permission as P
from app.modules.jury.domain.model import JurySession,JuryOutcome,JuryState,JuryDecision,JuryMember,JuryMemberRole,JuryVote,JuryVoteChoice,JuryMinutes
from app.modules.jury.domain.policies import (
    deliberate, ensure_academic_registration, ensure_course_results, ensure_curriculum_governs_cohort,
    complete_files, ensure_evidence_current, ensure_not_passed_already, ensure_quorum, incomplete_files, reason_to_postpone, ensure_student_in_scope, registered_courses,
    session_registrations, ensure_eligible_jury_member)
from app.modules.jury.application.ports import CampusAccess
from app.modules.jury.application.access import may_sit, require_right, require_session
from app.modules.jury.application.roster import Roster
from app.modules.jury.application.transcripts import Transcripts
from app.modules.jury.domain.lmd import LmdRules
from app.shared.application.ports.unit_of_work import transactional


class JuryCommands:
    def __init__(self,repo,campus:CampusAccess,students,unit_of_work,now,audit=None,academic=None,results=None,resits=None):
        self.transcripts=Transcripts(students,academic,results,resits);self.resits=resits;self.roster=Roster(repo,students)
        self.repo=repo;self.campus=campus;self.students=students;self.unit_of_work=unit_of_work;self.now=now;self.audit=audit;self.academic=academic
    def _get(self,institution,session_id):
        # Writers of one session are serialized: no vote can slip in while it is locked.
        self.repo.lock_session(session_id)
        return require_session(self.repo,institution,session_id)
    def _open(self,actor,institution,session_id,permission):
        """The locked session, once the actor's right over its cohort is checked."""
        require_right(self.campus,institution,actor,permission)
        x=self._get(institution,session_id)
        require_right(self.campus,institution,actor,permission,x.cohort_id)
        return x
    def _audit(self,actor,action,target,metadata=None):
        if self.audit:self.audit.record(actor_id=actor,action=action,target_type='jury',target_id=target,metadata=metadata or {})
    @transactional
    def create(self,actor,institution,cohort_id,academic_year_id,curriculum_id,name,min_credits,quorum=1,rules=None):
        require_right(self.campus,institution,actor,P.JURY_CREATE,cohort_id)
        cohort=self.campus.cohort(institution,cohort_id)
        if not cohort:raise ValueError('jury_cohort_not_found')
        JurySession.ensure_rule_is_valid(name,min_credits,quorum)
        if self.academic:
            binding=self.academic.binding_for_cohort(institution,cohort_id)
            curriculum=self.academic.curriculum(institution,curriculum_id)
            ensure_curriculum_governs_cohort(binding,curriculum,curriculum_id,academic_year_id,cohort)
        n=self.now();judged=LmdRules(**rules) if rules else None
        sitting=self.resits.latest_sitting(institution,cohort_id,academic_year_id,judged.semesters if judged else ()) if self.resits else 1
        x=JurySession(uuid4().hex,institution,cohort_id,curriculum_id,academic_year_id,name.strip(),float(min_credits),JuryState.DRAFT,1,actor,n,n,int(quorum),judged,None,sitting)
        self.repo.create(x);self._audit(actor,'jury.session.created',x.id);return x
    @transactional
    def evaluate(self,actor,institution,session_id,student_id,reason):
        session=self._open(actor,institution,session_id,P.JURY_EVALUATE)
        ensure_not_passed_already(student_id,self.roster.already_passed(session))
        return self._evaluate(actor,institution,session,student_id,reason)
    @transactional
    def evaluate_all(self,actor,institution,session_id,reason):
        """The whole cohort in one decision; students who cannot be judged are named, not hidden."""
        session=self._open(actor,institution,session_id,P.JURY_EVALUATE)
        session.ensure_open();JuryOutcome.ensure_reason(reason)
        done={o.id for o in self.repo.outcomes(session_id)};recorded=0;skipped=[];passed=self.roster.already_passed(session)
        for student in self.students.list_by_institution(institution):
            if student.cohort_id!=session.cohort_id:continue
            try:
                ensure_not_passed_already(student.id,passed)
                outcome=self._evaluate(actor,institution,session,student.id,reason)
            except ValueError as e:skipped.append({'student_id':student.id,'reason':str(e)});continue
            recorded+=outcome.id not in done
        return {'recorded':recorded,'skipped':skipped}
    @transactional
    def adopt_all(self,actor,institution,session_id,rationale):
        """One approval for every complete file this member has not voted on yet; earlier votes stand."""
        x=self._open(actor,institution,session_id,P.JURY_VOTE)
        x.ensure_open();self._ensure_voter(actor,session_id);adopted=0
        for outcome in complete_files(self.repo.outcomes(session_id)):
            votes=self.repo.votes(session_id,outcome.student_id)
            if any(v.account_id==actor for v in votes):continue
            v=JuryVote.cast(uuid4().hex,session_id,outcome.student_id,actor,outcome=outcome,votes=lambda:votes,choice=JuryVoteChoice.APPROVE,rationale=rationale,now=self.now());self.repo.save_vote(v);adopted+=1
        self._audit(actor,'jury.votes.adopted_together',session_id,{'files':adopted});return {'adopted':adopted}
    def _ensure_voter(self,actor,session_id):
        members={m.account_id:m for m in self.repo.members(session_id)}
        if actor not in members or not members[actor].voting: raise PermissionError('jury_voting_member_required')
    def _evaluate(self,actor,institution,session,student_id,reason):
        session_id=session.id
        session.ensure_open();JuryOutcome.ensure_reason(reason)
        existing=self.repo.outcome(session_id,student_id);digest=self._evidence_hash(session,student_id)
        if existing and existing.evidence_hash==digest:return existing
        student=self.students.get(student_id)
        ensure_student_in_scope(student,session,institution)
        registrations=session_registrations(session,self.students.registrations(student_id))
        ensure_academic_registration(registrations)
        courses=registered_courses(registrations,self.students.course_registrations(student_id))
        ensure_course_results(courses)
        average=honour=None
        if session.rules:
            t=self.transcripts.of_student(session,student_id);decision,earned,average,honour=t.decision,t.earned,t.average,t.honour
        else:decision,earned=deliberate(courses,session.min_credits)
        x=JuryOutcome(uuid4().hex,session.id,student_id,decision,earned,session.min_credits,digest,actor,reason.strip(),self.now(),average,honour)
        # New marks void the former decision and the votes cast on it.
        if existing:self.repo.discard_outcome(session_id,student_id)
        self.repo.save_outcome(x);self._audit(actor,'jury.outcome.recorded',x.id,{'student_id':student_id,'decision':decision.value,'evidence_hash':digest});return x
    @transactional
    def add_member(self,actor,institution,session_id,account_id,role='member',voting=True):
        x=self._open(actor,institution,session_id,P.JURY_MEMBERS)
        x.ensure_open()
        member=self.campus.active_member(institution,account_id)
        ensure_eligible_jury_member(may_sit(self.campus,institution,member,x.cohort_id))
        m=JuryMember.appoint(uuid4().hex,session_id,account_id,role=role,voting=voting,member=member,existing=lambda:self.repo.members(session_id),now=self.now()); self.repo.add_member(m); self._audit(actor,'jury.member.added',m.id,{'session_id':session_id,'account_id':account_id,'role':role}); return m
    @transactional
    def vote(self,actor,institution,session_id,student_id,choice,rationale):
        x=self._open(actor,institution,session_id,P.JURY_VOTE)
        x.ensure_open()
        self._ensure_voter(actor,session_id)
        v=JuryVote.cast(uuid4().hex,session_id,student_id,actor,outcome=self.repo.outcome(session_id,student_id),votes=lambda:self.repo.votes(session_id,student_id),choice=choice,rationale=rationale,now=self.now()); self.repo.save_vote(v); self._audit(actor,'jury.vote.cast',v.id,{'student_id':student_id,'choice':choice}); return v
    @transactional
    def generate_minutes(self,actor,institution,session_id):
        x=self._open(actor,institution,session_id,P.JURY_MINUTES)
        x.ensure_minutes_allowed()
        old=self.repo.minutes(session_id)
        if old:return old
        outcomes=self.repo.outcomes(session_id)
        payload=[{'student':o.student_id,'decision':o.decision.value,'credits':o.credits_earned,'evidence':o.evidence_hash,'votes':[(v.account_id,v.choice.value) for v in self.repo.votes(session_id,o.student_id)]} for o in outcomes]
        if x.deferral_reason:payload.append({'postponed_because':x.deferral_reason})
        digest=sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest(); m=JuryMinutes(uuid4().hex,session_id,digest,len(outcomes),actor,self.now()); self.repo.save_minutes(m); self._audit(actor,'jury.minutes.generated',m.id,{'session_id':session_id,'hash':digest}); return m
    @transactional
    def lock(self,actor,institution,session_id,expected_version,deferral_reason=None):
        """Closes on the complete files; the others wait for a later session, for a stated reason."""
        x=self._open(actor,institution,session_id,P.JURY_LOCK)
        x.ensure_version(expected_version);x.ensure_lockable(self.repo.outcomes(x.id))
        # A file whose marks have arrived since is judged, not postponed.
        ensure_evidence_current(incomplete_files(self.repo.outcomes(x.id)),lambda student_id:self._evidence_hash(x,student_id))
        postponed=reason_to_postpone(self.repo.outcomes(x.id),[s.id for s in self.roster.expected(x)],deferral_reason)
        active=[m for m in self.repo.members(x.id) if may_sit(self.campus,institution,self.campus.active_member(institution,m.account_id),x.cohort_id)]
        ensure_quorum(x,active,lambda:self.repo.outcomes(x.id),lambda student_id:self.repo.votes(x.id,student_id))
        ensure_evidence_current(self.repo.outcomes(x.id),lambda student_id:self._evidence_hash(x,student_id))
        y=x.locked(self.now(),postponed);self.repo.transition(y,x.row_version);self._audit(actor,'jury.session.locked',x.id,{'postponed':bool(postponed)});return y
    @transactional
    def publish(self,actor,institution,session_id,expected_version):
        x=self._open(actor,institution,session_id,P.JURY_PUBLISH)
        JurySession.ensure_version(x,expected_version);JurySession.ensure_publishable(x,lambda:self.repo.minutes(x.id))
        ensure_evidence_current(complete_files(self.repo.outcomes(x.id)),lambda student_id:self._evidence_hash(x,student_id))
        y=x.published(self.now());self.repo.transition(y,x.row_version);self._audit(actor,'jury.session.published',x.id);return y
    def _evidence_hash(self,session,student_id):return self.transcripts.evidence(session,student_id)
