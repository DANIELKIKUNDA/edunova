"""Write side of the content factory."""
from __future__ import annotations
import hashlib,json,re
from dataclasses import replace
from datetime import UTC,datetime
from uuid import uuid4
from app.shared.application.ports.unit_of_work import transactional
from app.modules.editorial.application.contracts import EditorialRole
from ..domain.model import *
from ..domain.policies import ensure_document_processed, usable_pages
from ..domain.generation import EVIDENCE_QUOTE_CHARS, generate_baseline_assets
from ..domain.quality import blocking_failures, gate_severity, has_complete_provenance, quality_score
from .authoring import AuthoredStudyMaterial, prepared_assets, AUTHORED_KINDS
from ..domain.ai_policy import (
    FactoryAiError, REMOTE_AI_PIPELINE, ensure_remote_metadata_matches,
    ensure_academic_medical_text_screened, ensure_same_medical_authorization,
)
from .quality import audit_assets


class ContentFactoryCommands:
    PIPELINE='content-factory-v1.1'; PROMPT='factory-governance-v2'
    AUTHORED_PIPELINE=REMOTE_AI_PIPELINE; AUTHORED_PROMPT='course-authoring-v1'
    PREPARED_PIPELINE='prepared-v1'; PREPARED_PROMPT='prepared-outside-v1'
    DEFAULT_ASSETS=DEFAULT_ASSETS
    def __init__(self,queries,unit_of_work,repo,ingestion_repo,ingestion_storage,now=lambda:datetime.now(UTC),audit=None,lease_seconds=DEFAULT_LEASE_SECONDS,max_attempts=DEFAULT_MAX_ATTEMPTS,writer=None,shelf=None): self.shelf=shelf; self.writer=writer; self.queries=queries; self.unit_of_work=unit_of_work; self.repo=repo; self.ingestion_repo=ingestion_repo; self.storage=ingestion_storage; self.now=now; self.audit=audit; self.lease_seconds=lease_seconds; self.max_attempts=max_attempts
    @transactional
    def create_run(self,actor_id,document_id,requested_assets=None,*,remote_medical_consent=None):
        self.queries.member(actor_id,EditorialRole.EDITOR); result=self.ingestion_repo.get_result_for_document(document_id); doc=self.ingestion_repo.get_document(document_id)
        ensure_document_processed(result,doc)
        assets=planned_assets(requested_assets or (AUTHORED_DEFAULT_ASSETS if self.writer else self.DEFAULT_ASSETS))
        pipeline,prompt=(self.AUTHORED_PIPELINE,self.AUTHORED_PROMPT) if self.writer else (self.PIPELINE,self.PROMPT)
        assets_json=json.dumps(assets,separators=(',',':')); existing=self.repo.find_idempotent(document_id,pipeline,assets_json)
        context=json.loads(self._context(doc))
        remote_binding=None
        if remote_medical_consent and not self.writer:
            raise FactoryAiError('factory_ai_medical_opt_in_required')
        if self.writer and set(assets) & AUTHORED_KINDS:
            remote_binding=self._check_remote_source(doc,result,requested_by=actor_id,declarations=remote_medical_consent)
        if existing:
            ensure_same_medical_authorization(existing.medical_authorization,remote_binding)
            return existing
        if remote_binding:
            ensure_academic_medical_text_screened(self._pages(result,expected_sha=result.artifact_sha256))
            context['remote_medical_consent']={**remote_binding,'authorized_at':self.now().isoformat()}
        context=json.dumps(context,sort_keys=True,separators=(',',':'))
        now=self.now(); run=FactoryRun(str(uuid4()),document_id,result.editorial_item_id,actor_id,FactoryState.QUEUED,pipeline,prompt,result.artifact_sha256,context,assets_json,now,now,max_attempts=self.max_attempts); self.repo.save_run(run); self._audit(actor_id,'content_factory.run.created',run.id,{'document_id':document_id,'assets':assets,'medical_remote_draft':bool(remote_binding)}); return run
    def process(self,actor_id,run_id):
        self.queries.member(actor_id,EditorialRole.EDITOR); run=self.queries.run(run_id)
        if run.is_ready_for_review:return run
        claim=run.claimed(actor_id,self.now(),self.lease_seconds); self.repo.replace_run(claim,expected=run); run=claim  # committed first: the claim survives a failure
        try:
            result=self.ingestion_repo.get_result_for_document(run.ingestion_document_id)
            requested=set(json.loads(run.requested_assets_json)); authored=None
            # The creation-time pipeline is authoritative, not the current environment.
            # No silent switch from deterministic generation to a paid remote worker.
            is_authored=run.pipeline_version==self.AUTHORED_PIPELINE and bool(requested & AUTHORED_KINDS)
            if is_authored:
                if not self.writer:
                    raise FactoryAiError('factory_ai_unavailable')
                self._validate_remote_claim(run)
                normalized=self._pages(result,expected_sha=run.source_sha256)
                if run.medical_authorization:
                    ensure_academic_medical_text_screened(normalized)
                # External calls remain outside the transaction. Recheck binding
                # and lease before *each* distinct remote ask.
                authored=AuthoredStudyMaterial(self.writer, before_call=lambda: self._validate_remote_claim(run),
                    academic_medicine=bool(run.medical_authorization))
                produced=list(authored.assets(normalized,requested))
            else:
                normalized=self._pages(result)
                produced=generate_baseline_assets(normalized,requested)
            # Assets, evidence, gates and the final state are committed together.
            with self.unit_of_work.transaction():
                return self._complete(actor_id,run,normalized,produced,{
                    'input_tokens':authored.input_tokens,'output_tokens':authored.output_tokens,
                    'provider_calls':authored.calls,'provider_cache_hits':authored.cache_hits} if authored else {})
        except Exception as e:
            # Never put raw remote/provider exceptions into user-visible run history.
            remote_run=run.pipeline_version==self.AUTHORED_PIPELINE
            safe_error=e if isinstance(e,FactoryAiError) or not remote_run else FactoryAiError('factory_ai_result_unavailable')
            failed=replace(run,state=FactoryState.FAILED,updated_at=self.now(),lease_owner=None,lease_expires_at=None,last_error=str(safe_error)[:1000])
            try: self.repo.replace_run(failed,expected=claim)
            except ValueError: pass  # another worker holds the run now; its state stands
            if safe_error is not e:
                raise safe_error from None
            raise
    @transactional
    def import_prepared(self,actor_id,document_id,material):
        """Material prepared outside the application; it still waits for the publisher's decision."""
        self.queries.member(actor_id,EditorialRole.EDITOR); result=self.ingestion_repo.get_result_for_document(document_id); doc=self.ingestion_repo.get_document(document_id)
        ensure_document_processed(result,doc)
        # The same file sent twice is the same run; a corrected file is a new one.
        digest=hashlib.sha256(json.dumps(material,ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:16]; pipeline=f'{self.PREPARED_PIPELINE}-{digest}'
        pages=self._pages(result); produced=prepared_assets(pages,material)
        assets_json=json.dumps(sorted({p[0] for p in produced}),separators=(',',':')); existing=self.repo.find_idempotent(document_id,pipeline,assets_json)
        if existing:return existing
        now=self.now(); run=FactoryRun(str(uuid4()),document_id,result.editorial_item_id,actor_id,FactoryState.QUEUED,pipeline,self.PREPARED_PROMPT,result.artifact_sha256,self._context(doc),assets_json,now,now,max_attempts=self.max_attempts).claimed(actor_id,now,self.lease_seconds)
        self.repo.save_run(run); return self._complete(actor_id,run,pages,produced)
    @transactional
    def cancel(self,actor_id,run_id):
        self.queries.member(actor_id,EditorialRole.EDITOR); run=self.queries.run(run_id)
        if run.is_past_cancelling: return run
        before=run; run=run.cancelled(self.now()); self.repo.replace_run(run,expected=before); self._audit(actor_id,'content_factory.run.cancelled',run.id,{}); return run
    @transactional
    def release_to_students(self,actor_id,run_id):
        """The publisher's explicit decision: nothing reaches students on its own."""
        self.queries.member(actor_id,EditorialRole.PUBLISHER); run=self.queries.run(run_id); run.ensure_releasable()
        out=self.shelf.publish(editorial_item_id=run.editorial_item_id,assets=self.repo.assets(run.id),published_by=actor_id,published_at=self.now())
        self._audit(actor_id,'content_factory.run.released',run.id,out); return out
    def _context(self,doc):
        batch=self.ingestion_repo.get_batch(doc.batch_id); return json.dumps({'content_kind':batch.defaults.content_kind,'faculty_domain':batch.defaults.faculty_domain,'program':batch.defaults.program,'level':batch.defaults.level,'semester':batch.defaults.semester,'risk':batch.defaults.risk,'rights_status':batch.defaults.rights_status},sort_keys=True,separators=(',',':'))
    def _check_remote_source(self,doc,result,*,requested_by,declarations):
        # The real provider adapter exposes the remote policy. Local test writers
        # have no external transport and need not perform this preflight.
        check=getattr(self.writer,'check_source',None)
        if check is None:
            return None
        metadata=json.loads(self._context(doc))
        check(rights=metadata['rights_status'],risk=metadata['risk'],kind=metadata['content_kind'],declarations=declarations)
        if not result.editorial_item_id:
            raise FactoryAiError('factory_ai_source_not_authorized')
        item=self.queries.editorial.item(result.editorial_item_id)
        ensure_remote_metadata_matches(metadata,item)
        check(rights=item.rights_status,risk=item.risk,kind=item.kind,declarations=declarations)
        if not declarations:
            return None
        # Only valid explicit medical consent (not a separate source label or
        # generic checkbox) creates this provenance binding.
        if not self.writer.allow_academic_medicine or metadata.get('risk') != 'medical':
            return None
        self.queries.member(requested_by,EditorialRole.EDITOR)
        review=self.queries.editorial.approved_medical_source(item.id,document_id=doc.id,artifact_key=result.artifact_key,
            source_checksum=doc.checksum_sha256,requested_by=requested_by)
        if not review:
            raise FactoryAiError('factory_ai_medical_source_review_required')
        return {'declarations':declarations,'review':review,'source_sha256':result.artifact_sha256,
            'provider_fingerprint':self.writer.provider_fingerprint,'authorized_by':requested_by}
    def _validate_remote_claim(self,run):
        run.ensure_current_claim(self.repo.get_run(run.id),self.now())
        result=self.ingestion_repo.get_result_for_document(run.ingestion_document_id)
        doc=self.ingestion_repo.get_document(run.ingestion_document_id)
        ensure_document_processed(result,doc)
        if result.editorial_item_id != run.editorial_item_id or result.artifact_sha256 != run.source_sha256:
            raise FactoryAiError('factory_ai_source_changed')
        stored=run.medical_authorization
        current=self._check_remote_source(doc,result,requested_by=run.requested_by,declarations=stored.get('declarations') if stored else None)
        ensure_same_medical_authorization(stored,current)
    def _pages(self,result,expected_sha=None):
        artifact=self.storage.read(result.artifact_key)
        if expected_sha is not None and (result.artifact_sha256!=expected_sha or hashlib.sha256(artifact).hexdigest()!=expected_sha):
            raise FactoryAiError('factory_ai_source_changed')
        return usable_pages(json.loads(artifact.decode('utf-8')).get('pages') or [])
    def _complete(self,actor_id,claim,normalized,produced,usage={}):
        run=claim
        generated=[]
        for kind,title,payload,pstart,pend,quote,conf in produced:
            canon=json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':')); a=FactoryAsset(str(uuid4()),run.id,AssetKind(kind),1+sum(1 for x in generated if x.kind.value==kind),title,canon,hashlib.sha256(canon.encode()).hexdigest(),conf,'draft',self.now()); self.repo.save_asset(a); generated.append(a); q=quote[:EVIDENCE_QUOTE_CHARS]; self.repo.save_evidence(EvidenceLink(str(uuid4()),run.id,a.id,run.ingestion_document_id,pstart,pend,q,hashlib.sha256(q.encode()).hexdigest(),self.now()))
        gates=self._quality(run,normalized,generated); [self.repo.save_gate(g) for g in gates]; blocking=blocking_failures(gates)
        score=quality_score(gates)
        state=FactoryState.FAILED if blocking else FactoryState.READY_FOR_REVIEW; run=replace(run,state=state,completed_at=self.now(),updated_at=self.now(),lease_owner=None,lease_expires_at=None,quality_score=score,last_error='quality_gate_blocked' if blocking else None); self.repo.replace_run(run,expected=claim); self._audit(actor_id,'content_factory.run.completed',run.id,{'state':state.value,'quality_score':score,'asset_count':len(generated),**usage}); return run
    def _quality(self,run,pages,assets):
        now=self.now(); ev=self.repo.evidence(run.id); kinds={a.kind.value for a in assets}; requested=set(json.loads(run.requested_assets_json)); coverage=has_complete_provenance(ev,assets)
        gates=[QualityGate(str(uuid4()),run.id,'source_text_present',GateSeverity.BLOCKING,bool(pages),'Source OCR/extracted text must exist.',now),QualityGate(str(uuid4()),run.id,'provenance_complete',GateSeverity.BLOCKING,coverage,'Every generated asset must have page-level evidence.',now),QualityGate(str(uuid4()),run.id,'requested_assets_covered',GateSeverity.WARNING,requested.issubset(kinds),'Requested pedagogical families should be generated when source permits.',now),QualityGate(str(uuid4()),run.id,'human_review_required',GateSeverity.INFO,True,'Output ends READY_FOR_REVIEW; publication is never automatic.',now)]
        evidence=self.repo.evidence(run.id)
        for f in audit_assets(assets,evidence,pages):
            severity=gate_severity(f.blocking)
            gates.append(QualityGate(str(uuid4()),run.id,f.code,severity,f.passed,f.detail,now))
        return gates
    def _audit(self,actor,action,id,meta):
        if self.audit:self.audit.write(actor_id=actor,action=action,entity_type='content_factory_run',entity_id=id,metadata=meta)
