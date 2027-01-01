"""Read side of editorial: never writes."""
from __future__ import annotations
from datetime import UTC, datetime
from app.modules.editorial.domain.model import *
from app.modules.editorial.domain.medical_source import approved_medical_review

def _now(): return datetime.now(UTC)


class EditorialQueries:
    def __init__(self, repo, audit=None, now=_now): self.repo=repo; self.audit=audit; self.now=now
    def member(self, actor_id:str)->EditorialMember:
        m=self.repo.get_member(actor_id)
        if not m or not m.active: raise PermissionError('editorial_access_denied')
        return m
    def require(self, actor_id:str, *roles:EditorialRole):
        m=self.member(actor_id)
        if not m.may_act_as(*roles): raise PermissionError('editorial_role_denied')
        return m
    def item(self,item_id):
        item=self.repo.get_item(item_id)
        if not item: raise ValueError('editorial_item_not_found')
        return item
    def approved_medical_source(self,item_id,*,document_id,artifact_key,source_checksum,requested_by):
        # Read only the metadata needed for proof, not editorial comments or audit history.
        item=self.item(item_id)
        revision=self.repo.get_revision(item.current_revision_id) if item.current_revision_id else None
        reviews=self.repo.list_reviews(item_id)
        relevant=[r for r in reviews if revision and r.revision_id==revision.id]
        reviewer=self.repo.get_member(relevant[-1].reviewer_id) if relevant else None
        return approved_medical_review(item,revision,reviews,reviewer,document_id=document_id,
            artifact_key=artifact_key,source_checksum=source_checksum,requested_by=requested_by)
    def members(self, actor_id:str): self.require(actor_id, EditorialRole.OWNER); return self.repo.list_members()
    def quality_gates(self, actor_id:str,item_id:str,phase:str='review'):
        self.member(actor_id); item=self.item(item_id); rev=self.repo.get_revision(item.current_revision_id) if item.current_revision_id else None; sources=self.repo.list_sources(item.id)
        rights_review=item.rights_allow_review
        rights_publish=item.rights_allow_publication
        ocr_ok=all(s.ocr_confidence is None or s.human_verified for s in sources)
        src_ok=bool(rev and rev.source_fingerprint.strip()) if item.is_high_risk else True
        ai_ok=bool(not rev or not rev.ai_generated or (rev.prompt_version or '').strip())
        gates=[QualityGateResult('revision_required',rev is not None,'Révision courante','Une révision est nécessaire.'),QualityGateResult('distribution_rights_not_cleared',rights_publish if phase=='publish' else rights_review,'Droits de diffusion','Les droits doivent être documentés.'),QualityGateResult('ocr_source_requires_human_verification',ocr_ok,'OCR vérifié','Tout OCR doit être vérifié humainement.'),QualityGateResult('high_risk_source_required',src_ok,'Traçabilité des sources','Les contenus à risque élevé doivent être sourcés.'),QualityGateResult('ai_prompt_version_required',ai_ok,'Provenance IA','La version du prompt doit être conservée.')]
        if phase=='publish' and rev:
            approved=[r for r in self.repo.list_reviews(item.id) if r.revision_id==rev.id and r.decision=='approved']
            gates.append(QualityGateResult('approved_review_required',bool(approved),'Relecture approuvée','La révision doit avoir une approbation valide.'))
        return tuple(gates)
    def detail(self, actor_id:str,item_id:str):
        self.member(actor_id); item=self.item(item_id)
        audit=tuple(self.audit.list_for_entity(entity_type='editorial_item',entity_id=item_id,limit=200)) if self.audit and hasattr(self.audit,'list_for_entity') else ()
        return {'item':item,'revisions':self.repo.list_revisions(item_id),'sources':self.repo.list_sources(item_id),'reviews':self.repo.list_reviews(item_id),'publications':self.repo.list_publications(item_id),'assignments':self.repo.list_assignments(item_id=item_id),'review_gates':self.quality_gates(actor_id,item_id,'review'),'publish_gates':self.quality_gates(actor_id,item_id,'publish'),'audit':audit}
    def search(self, actor_id:str, **filters): self.member(actor_id); return self.repo.search_items(**filters)
    def dashboard(self, actor_id:str):
        self.member(actor_id); items=self.repo.list_items(limit=1000); counts={s.value:0 for s in EditorialState}
        for i in items: counts[i.state.value]+=1
        assignments=self.repo.list_assignments(active_only=True); now=self.now(); overdue=sum(1 for a in assignments if a.due_at and a.due_at<now)
        mine=sum(1 for a in assignments if a.assignee_id==actor_id)
        return {'counts':counts,'total':len(items),'needs_review':counts['in_review'],'changes_requested':counts['changes_requested'],'approved_to_publish':counts['approved'],'active_assignments':len(assignments),'overdue_assignments':overdue,'my_assignments':mine}
    def list_items(self, actor_id:str, state=None):
        self.member(actor_id); return self.repo.list_items(state=state, limit=500)
    def find_item_by_source_fingerprint(self, fingerprint:str): return self.repo.find_item_by_source_fingerprint(fingerprint)
    def item_revisions(self, item_id:str): return self.repo.list_revisions(item_id)
    def source_by_checksum(self, checksum:str): return self.repo.find_source_by_checksum(checksum)
