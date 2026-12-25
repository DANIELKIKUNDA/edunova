from dataclasses import dataclass, replace
from datetime import datetime
from hashlib import sha256 as _sha256
from enum import StrEnum
class ResearchKind(StrEnum): TFC='tfc'; MEMOIRE='memoire'; THESE='these'
class ResearchState(StrEnum): PROPOSED='proposed'; APPROVED='approved'; IN_PROGRESS='in_progress'; READY_FOR_DEFENSE='ready_for_defense'; DEFENDED='defended'; CANCELLED='cancelled'
class RevisionState(StrEnum): SUBMITTED='submitted'; CHANGES_REQUESTED='changes_requested'; APPROVED='approved'
TRANSITIONS={ResearchState.PROPOSED:{ResearchState.APPROVED,ResearchState.CANCELLED},ResearchState.APPROVED:{ResearchState.IN_PROGRESS,ResearchState.CANCELLED},ResearchState.IN_PROGRESS:{ResearchState.READY_FOR_DEFENSE,ResearchState.CANCELLED},ResearchState.READY_FOR_DEFENSE:{ResearchState.DEFENDED,ResearchState.IN_PROGRESS}}
@dataclass(frozen=True)
class ResearchProject:
    id:str; institution_id:str; student_id:str; academic_registration_id:str; kind:ResearchKind; title:str; supervisor_account_id:str; state:ResearchState; version:int; created_at:datetime; updated_at:datetime

    @staticmethod
    def ensure_student_eligible(student,institution_id):
        if not student or student.institution_id!=institution_id or student.state!='active':
            raise ValueError('research_student_scope_mismatch')

    @staticmethod
    def ensure_active_registration(registrations,registration_id,institution_id):
        if not any(r.id==registration_id and r.institution_id==institution_id and r.state=='enrolled' for r in registrations):
            raise ValueError('research_active_registration_required')

    @staticmethod
    def propose(id,institution_id,student_id,academic_registration_id,*,kind,title,supervisor,supervisor_account_id,now):
        if not supervisor or supervisor.role=='student':
            raise ValueError('research_supervisor_invalid')
        title=title.strip()
        if len(title)<5 or len(title)>500:
            raise ValueError('research_title_invalid')
        return ResearchProject(id,institution_id,student_id,academic_registration_id,ResearchKind(kind),title,supervisor_account_id,ResearchState.PROPOSED,1,now,now)

    def _moved_to(self,state,now):
        return replace(self,state=state,version=self.version+1,updated_at=now)

    def transition(self,state,expected_version,reason,revisions,now):
        """`revisions` returns the revisions; a defense needs the latest one approved."""
        if not reason.strip():
            raise ValueError('research_reason_required')
        if self.version!=expected_version:
            raise ValueError('research_concurrent_modification')
        target=ResearchState(state)
        if target not in TRANSITIONS.get(self.state,set()):
            raise ValueError('research_invalid_transition')
        if target==ResearchState.READY_FOR_DEFENSE:
            existing=revisions()
            if not existing or existing[-1].state!=RevisionState.APPROVED:
                raise ValueError('research_approved_revision_required')
        return self._moved_to(target,now)

    def submit_revision(self,id,revisions,*,document_ref,sha256_hex,student_note,now):
        """One revision under review at a time, identified by its SHA-256.

        `revisions` returns the revisions already submitted."""
        if self.state not in {ResearchState.APPROVED,ResearchState.IN_PROGRESS}:
            raise ValueError('research_revision_state_invalid')
        if len(sha256_hex)!=64 or any(c not in '0123456789abcdefABCDEF' for c in sha256_hex):
            raise ValueError('research_sha256_invalid')
        existing=revisions()
        if existing and existing[-1].state==RevisionState.SUBMITTED:
            raise ValueError('research_revision_pending_review')
        return ResearchRevision(id,self.id,len(existing)+1,document_ref.strip(),sha256_hex.lower(),RevisionState.SUBMITTED,student_note.strip(),None,now,None)

    def ensure_ready_for_defense(self):
        if self.state!=ResearchState.READY_FOR_DEFENSE:
            raise ValueError('research_not_ready_for_defense')

    def after_defense(self,decision,now):
        """A final verdict closes the work; an adjournment (None) leaves it open."""
        if decision not in {'passed','failed'}:
            return None
        return self._moved_to(ResearchState.DEFENDED,now)
@dataclass(frozen=True)
class ResearchRevision:
    id:str; project_id:str; number:int; document_ref:str; sha256:str; state:RevisionState; student_note:str; reviewer_note:str|None; created_at:datetime; reviewed_at:datetime|None

    @staticmethod
    def ensure_reviewable(revision):
        if not revision or revision.state!=RevisionState.SUBMITTED:
            raise ValueError('research_revision_not_reviewable')

    def review(self,decision,note,now):
        state=RevisionState(decision)
        if state not in {RevisionState.APPROVED,RevisionState.CHANGES_REQUESTED}:
            raise ValueError('research_revision_decision_invalid')
        if state==RevisionState.CHANGES_REQUESTED and not note.strip():
            raise ValueError('research_review_note_required')
        return replace(self,state=state,reviewer_note=note.strip() or None,reviewed_at=now)
@dataclass(frozen=True)
class Defense:
    id:str; project_id:str; scheduled_at:datetime; room:str; chair_account_id:str; secretary_account_id:str; status:str; decision:str|None; score:float|None; minutes_sha256:str|None; created_at:datetime

    @staticmethod
    def ensure_separate_roles(chair_account_id,secretary_account_id):
        if chair_account_id==secretary_account_id:
            raise ValueError('research_defense_separation_required')

    @staticmethod
    def ensure_eligible_member(member):
        if not member or member.role=='student':
            raise ValueError('research_defense_member_invalid')

    @staticmethod
    def ensure_none_scheduled(existing):
        if existing:
            raise ValueError('research_defense_already_scheduled')

    @staticmethod
    def ensure_awaiting_result(defense):
        if not defense or defense.status!='scheduled':
            raise ValueError('research_defense_not_scheduled')

    def complete(self,decision,score,minutes_text):
        if decision not in {'passed','failed','adjourned'}:
            raise ValueError('research_defense_decision_invalid')
        if score is not None and not 0<=score<=100:
            raise ValueError('research_defense_score_invalid')
        if not minutes_text.strip():
            raise ValueError('research_defense_minutes_required')
        return replace(self,status='completed',decision=decision,score=score,minutes_sha256=_sha256(minutes_text.encode()).hexdigest())
