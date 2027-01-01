from __future__ import annotations
import json
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

class EditorialRole(StrEnum):
    OWNER='owner'; EDITOR='editor'; REVIEWER='reviewer'; PUBLISHER='publisher'
class EditorialState(StrEnum):
    INGESTED='ingested'; DRAFT='draft'; IN_REVIEW='in_review'; CHANGES_REQUESTED='changes_requested'; APPROVED='approved'; PUBLISHED='published'; ARCHIVED='archived'; REJECTED='rejected'
class ContentKind(StrEnum):
    COURSE='course'; ASSESSMENT='assessment'; QUESTION_SET='question_set'; SUMMARY='summary'; FLASHCARDS='flashcards'; SOLUTION='solution'; AUDIO_SCRIPT='audio_script'; OTHER='other'
class RightsStatus(StrEnum):
    UNKNOWN='unknown'; INTERNAL_ONLY='internal_only'; AUTHORIZED='authorized'; PUBLIC_DOMAIN='public_domain'; RESTRICTED='restricted'
class RiskLevel(StrEnum):
    STANDARD='standard'; MEDICAL='medical'; HIGH_STAKES='high_stakes'
class AssignmentStage(StrEnum):
    REVIEW='review'; PUBLICATION='publication'; EDITING='editing'

HIGH_RISK_CHECKS=('factual_accuracy','source_traceability','scope_alignment','language_quality','safety')
STANDARD_CHECKS=('source_traceability','structure_quality','rights_checked')

@dataclass(frozen=True)
class EditorialMember:
    account_id:str; role:EditorialRole; active:bool=True

    def may_act_as(self, *roles):
        """An owner may act in every editorial role."""
        return self.role in roles or self.role == EditorialRole.OWNER

    @staticmethod
    def appoint(actor_id, account_id, role, active):
        """An owner cannot deactivate or demote their own account."""
        if actor_id==account_id and (not active or role!=EditorialRole.OWNER): raise ValueError('owner_cannot_remove_own_owner_role')
        return EditorialMember(account_id=account_id,role=role,active=active)
@dataclass(frozen=True)
class EditorialItem:
    id:str; kind:ContentKind; title:str; faculty_domain:str; program:str; level:str; semester:str|None; state:EditorialState; risk:RiskLevel; rights_status:RightsStatus; rights_note:str; source_fingerprint:str; created_by:str; created_at:datetime; updated_at:datetime; current_revision_id:str|None=None; published_revision_id:str|None=None; row_version:int=1

    @property
    def is_high_risk(self):
        return self.risk in {RiskLevel.MEDICAL,RiskLevel.HIGH_STAKES}

    @property
    def rights_allow_review(self):
        return self.rights_status not in {RightsStatus.UNKNOWN,RightsStatus.RESTRICTED}

    @property
    def rights_allow_publication(self):
        return self.rights_status in {RightsStatus.AUTHORIZED,RightsStatus.PUBLIC_DOMAIN}

    def ensure_titled(self):
        if not self.title: raise ValueError('title_required')

    def ensure_version(self, expected_version):
        if expected_version is not None and self.row_version!=int(expected_version): raise ValueError('editorial_concurrent_modification')

    def ensure_metadata_editable(self):
        if self.state in {EditorialState.IN_REVIEW,EditorialState.APPROVED,EditorialState.ARCHIVED}: raise ValueError('item_metadata_locked_in_current_state')
        if self.state==EditorialState.PUBLISHED: raise ValueError('published_item_requires_new_revision')

    def ensure_revisable(self):
        if self.state == EditorialState.ARCHIVED: raise ValueError('archived_item_is_immutable')

    def ensure_archivable(self):
        if self.state == EditorialState.ARCHIVED: raise ValueError('archived_item_is_immutable')

    def ensure_quality_gates_passed(self, gates):
        """The first failed gate names the refusal."""
        failed=[g for g in gates if not g.passed]
        if failed: raise ValueError(failed[0].code)

    def ensure_in_review(self):
        if self.state != EditorialState.IN_REVIEW or not self.current_revision_id: raise ValueError('item_not_in_review')

    def ensure_four_eyes(self, revision, reviewer_id):
        if self.is_high_risk and revision.created_by==reviewer_id: raise ValueError('four_eyes_required')

    def review_decision(self, id, revision, reviewer_id, *, approve, comment, checklist, quality_score, now):
        """Approval needs the full checklist for the risk level; refusal needs a comment."""
        checklist={str(k):bool(v) for k,v in (checklist or {}).items()}
        if approve:
            required=HIGH_RISK_CHECKS if self.is_high_risk else STANDARD_CHECKS
            missing=[k for k in required if checklist.get(k) is not True]
            if missing: raise ValueError('review_checklist_incomplete')
        elif not comment.strip(): raise ValueError('review_comment_required')
        if quality_score is None and checklist:
            quality_score=round(100*sum(1 for v in checklist.values() if v)/max(1,len(checklist)))
        if quality_score is not None and not 0<=int(quality_score)<=100: raise ValueError('quality_score_out_of_range')
        decision='approved' if approve else 'changes_requested'
        return ReviewDecision(id,self.id,revision.id,reviewer_id,decision,comment.strip(),now(),json.dumps(checklist,sort_keys=True),quality_score)

    def reviewed(self, approve, now):
        return replace(self,state=EditorialState.APPROVED if approve else EditorialState.CHANGES_REQUESTED,updated_at=now)

    def ensure_publishable(self, changelog):
        if self.state != EditorialState.APPROVED or not self.current_revision_id: raise ValueError('approved_revision_required')
        if self.rights_status not in {RightsStatus.AUTHORIZED,RightsStatus.PUBLIC_DOMAIN, RightsStatus.INTERNAL_ONLY}: raise ValueError('distribution_rights_not_cleared')
        if self.rights_status==RightsStatus.INTERNAL_ONLY: raise ValueError('internal_only_cannot_publish')
        if not changelog.strip(): raise ValueError('publication_changelog_required')

    def ensure_separation_of_duties(self, revision, reviews, publisher_id):
        """High-risk content: the publisher is neither the author nor the last approver."""
        approved=[r for r in reviews if r.revision_id==revision.id and r.decision=='approved']
        if not approved: raise ValueError('approved_review_required')
        reviewer=approved[-1].reviewer_id
        if publisher_id in {reviewer,revision.created_by}: raise ValueError('high_risk_separation_of_duties_required')

    def ensure_open_to_review_assignment(self):
        if self.state!=EditorialState.IN_REVIEW: raise ValueError('review_assignment_requires_in_review')

    def ensure_open_to_publication_assignment(self):
        if self.state!=EditorialState.APPROVED: raise ValueError('publication_assignment_requires_approved')
@dataclass(frozen=True)
class EditorialRevision:
    id:str; item_id:str; revision_no:int; payload_json:str; source_fingerprint:str; ai_generated:bool; prompt_version:str|None; created_by:str; created_at:datetime; note:str=''
@dataclass(frozen=True)
class ReviewDecision:
    id:str; item_id:str; revision_id:str; reviewer_id:str; decision:str; comment:str; created_at:datetime; checklist_json:str='{}'; quality_score:int|None=None
@dataclass(frozen=True)
class PublicationRecord:
    id:str; item_id:str; revision_id:str; publisher_id:str; published_at:datetime; changelog:str
@dataclass(frozen=True)
class EditorialSource:
    id:str; item_id:str; filename:str; mime_type:str|None; checksum_sha256:str; size_bytes:int|None; storage_locator:str|None; ocr_confidence:float|None; human_verified:bool; imported_by:str; created_at:datetime

    @staticmethod
    def normalized_checksum(checksum_sha256):
        checksum=checksum_sha256.strip().lower()
        if len(checksum)!=64 or any(c not in '0123456789abcdef' for c in checksum): raise ValueError('sha256_required')
        return checksum

    def verify(self, verifier_id):
        """Whoever imported an OCR source cannot vouch for it."""
        if self.imported_by==verifier_id and self.ocr_confidence is not None:
            raise ValueError('source_verification_requires_second_person')
        return replace(self,human_verified=True)
@dataclass(frozen=True)
class EditorialAssignment:
    id:str; item_id:str; stage:AssignmentStage; assignee_id:str; assigned_by:str; due_at:datetime|None; active:bool; created_at:datetime
@dataclass(frozen=True)
class QualityGateResult:
    code:str; passed:bool; label:str; detail:str=''
