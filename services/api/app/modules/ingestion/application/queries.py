"""Read side of ingestion: never writes."""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from app.modules.editorial.application.contracts import EditorialRole

from .ports import IngestionRepository, StagingStorage
from ..domain.model import BatchMetrics, BatchState, DocumentState, JobState


class IngestionQueries:
    def __init__(self, *, repository: IngestionRepository, storage: StagingStorage, editorial,
                 now=lambda: datetime.now(UTC), sla_pending_minutes: int = 30, audit=None) -> None:
        self.repo = repository
        self.storage = storage
        self.editorial = editorial
        self.now = now
        self.sla_pending_minutes = sla_pending_minutes
        self.audit = audit

    def member(self, actor_id: str, *roles: EditorialRole):
        m = self.editorial.member(actor_id)
        if roles and m.role not in roles and m.role != EditorialRole.OWNER:
            raise PermissionError("ingestion_role_required")
        return m

    def batch(self,batch_id):
        b=self.repo.get_batch(batch_id)
        if not b: raise ValueError("ingestion_batch_not_found")
        return b

    def document(self,document_id):
        d=self.repo.get_document(document_id)
        if not d: raise ValueError("ingestion_document_not_found")
        return d

    def batches(self, actor_id: str, *, limit: int = 50, offset: int = 0):
        self.member(actor_id)
        return self.repo.list_batches(limit=limit, offset=offset)

    def detail(self, actor_id: str, batch_id: str):
        self.member(actor_id)
        batch = self.batch(batch_id)
        docs = self.repo.list_documents(batch_id)
        jobs = self.repo.list_jobs(batch_id)
        results = self.repo.list_results(batch_id)
        audit=tuple(self.audit.list_for_entity(entity_type="ingestion_batch",entity_id=batch_id,limit=300)) if self.audit and hasattr(self.audit,"list_for_entity") else ()
        return {"batch": batch, "documents": docs, "jobs": jobs, "results": results, "metrics": self.metrics(actor_id, batch_id), "audit": audit}

    def preview(self, actor_id:str, document_id:str, page:int=1) -> dict:
        self.member(actor_id); doc=self.document(document_id); result=self.repo.get_result_for_document(document_id)
        if not result: raise ValueError("ingestion_result_not_found")
        raw=json.loads(self.storage.read(result.artifact_key).decode("utf-8"))
        pages=raw.get("pages",[]); selected=next((p for p in pages if int(p.get("number",0))==page),None)
        if selected is None: raise ValueError("preview_page_not_found")
        questions=[q for q in raw.get("questions",[]) if int(q.get("start_page",0))<=page<=int(q.get("end_page",0))]
        return {"document_id":doc.id,"filename":doc.filename,"page":selected,"questions":questions,"quality":raw.get("quality",{}),"editorial_item_id":result.editorial_item_id}

    def dashboard(self, actor_id:str) -> dict:
        self.member(actor_id); batches=self.repo.list_batches(limit=200,offset=0)
        states={s.value:0 for s in BatchState}; backlog=dead=0; oldest=None
        for b in batches:
            states[b.state.value]+=1
            jobs=self.repo.list_jobs(b.id)
            for j in jobs:
                if j.state in {JobState.PENDING,JobState.RETRY,JobState.LEASED}:
                    backlog+=1; oldest=j.created_at if oldest is None or j.created_at<oldest else oldest
                if j.state==JobState.DEAD_LETTER: dead+=1
        age=max(0,int((self.now()-oldest).total_seconds())) if oldest else None
        return {"batches":len(batches),"states":states,"backlog_jobs":backlog,"dead_letter_jobs":dead,"oldest_pending_seconds":age,"sla_breached":bool(age is not None and age>self.sla_pending_minutes*60)}

    def metrics(self, actor_id: str, batch_id: str) -> BatchMetrics:
        self.member(actor_id); self.batch(batch_id)
        docs=self.repo.list_documents(batch_id); jobs=self.repo.list_jobs(batch_id); now=self.now()
        counts={s:sum(1 for d in docs if d.state==s) for s in DocumentState}
        pending=[j for j in jobs if j.state in {JobState.PENDING,JobState.RETRY,JobState.LEASED}]
        oldest=min((j.created_at for j in pending),default=None)
        oldest_seconds=max(0,int((now-oldest).total_seconds())) if oldest else None
        completed=[j for j in jobs if j.state==JobState.SUCCEEDED and j.completed_at]
        if completed:
            span=max(1.0,(max(j.completed_at for j in completed)-min(j.created_at for j in completed)).total_seconds()/3600)
            throughput=round(len(completed)/span,2)
        else: throughput=0.0
        terminal=counts[DocumentState.SUCCEEDED]+counts[DocumentState.DEAD_LETTER]
        success_rate=round(counts[DocumentState.SUCCEEDED]/terminal,4) if terminal else 0.0
        warnings=[]
        if oldest_seconds is not None and oldest_seconds>self.sla_pending_minutes*60:warnings.append("pending_sla_breached")
        if counts[DocumentState.DEAD_LETTER]>0:warnings.append("dead_letter_present")
        return BatchMetrics(len(docs),counts[DocumentState.ACCEPTED],counts[DocumentState.REJECTED],counts[DocumentState.QUEUED],counts[DocumentState.PROCESSING],counts[DocumentState.SUCCEEDED],counts[DocumentState.FAILED],counts[DocumentState.DEAD_LETTER],counts[DocumentState.CANCELLED],oldest_seconds,throughput,success_rate,tuple(warnings))

    def check_manifest(self, actor_id: str, batch_id: str) -> dict:
        self.member(actor_id)
        batch = self.batch(batch_id)
        if not batch.manifest_sha256 or not batch.manifest_json:
            raise ValueError("batch_manifest_not_frozen")
        calculated = hashlib.sha256(batch.manifest_json.encode("utf-8")).hexdigest()
        hash_valid = calculated == batch.manifest_sha256
        try:
            snapshot = json.loads(batch.manifest_json)
        except json.JSONDecodeError:
            return {"batch_id": batch.id, "valid": False, "hash_valid": False, "documents_valid": False, "reason": "manifest_json_invalid"}
        current = {d.id: d for d in self.repo.list_documents(batch_id)}
        mismatches = []
        for expected in snapshot.get("documents", []):
            doc = current.get(expected.get("id"))
            if doc is None:
                mismatches.append({"document_id": expected.get("id"), "reason": "document_missing"})
                continue
            for field in ("filename", "checksum_sha256", "detected_mime_type", "size_bytes", "page_count", "duplicate_of_document_id"):
                if getattr(doc, field) != expected.get(field):
                    mismatches.append({"document_id": doc.id, "field": field, "reason": "immutable_field_changed"})
        valid = hash_valid and not mismatches
        return {"batch_id": batch.id, "valid": valid, "hash_valid": hash_valid, "documents_valid": not mismatches, "manifest_sha256": batch.manifest_sha256, "calculated_sha256": calculated, "schema_version": snapshot.get("schema_version"), "document_count": len(snapshot.get("documents", [])), "mismatches": mismatches}
