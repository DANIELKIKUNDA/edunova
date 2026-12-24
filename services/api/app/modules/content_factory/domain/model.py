from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

class FactoryState(StrEnum):
    QUEUED='queued'; PROCESSING='processing'; READY_FOR_REVIEW='ready_for_review'; FAILED='failed'; CANCELLED='cancelled'
class AssetKind(StrEnum):
    OUTLINE='outline'; SUMMARY_EXPRESS='summary_express'; SUMMARY_DETAILED='summary_detailed'; FLASHCARD='flashcard'; QUIZ='quiz'; EXERCISE='exercise'; RAG_CHUNK='rag_chunk'; CONCEPT='concept'
class GateSeverity(StrEnum):
    BLOCKING='blocking'; WARNING='warning'; INFO='info'

DEFAULT_ASSETS=('outline','summary_express','summary_detailed','flashcard','quiz','rag_chunk','concept')

def planned_assets(requested):
    """Requested families, deduplicated and ordered; only known kinds can be produced."""
    assets=tuple(sorted(set(requested or DEFAULT_ASSETS))); invalid=set(assets)-{x.value for x in AssetKind}
    if invalid: raise ValueError('unsupported_factory_asset')
    return assets

@dataclass(frozen=True, slots=True)
class FactoryRun:
    id:str; ingestion_document_id:str; editorial_item_id:str|None; requested_by:str; state:FactoryState; pipeline_version:str; prompt_version:str; source_sha256:str; academic_context_json:str; requested_assets_json:str; created_at:datetime; updated_at:datetime; started_at:datetime|None=None; completed_at:datetime|None=None; lease_owner:str|None=None; lease_expires_at:datetime|None=None; attempt:int=0; max_attempts:int=3; last_error:str|None=None; quality_score:int|None=None

    def claimed(self, actor_id, now, lease_seconds):
        """Only a queued or failed run can be taken for processing."""
        if self.state not in {FactoryState.QUEUED,FactoryState.FAILED}: raise ValueError('factory_run_not_processable')
        return replace(self,state=FactoryState.PROCESSING,started_at=self.started_at or now,updated_at=now,lease_owner=actor_id,lease_expires_at=now+timedelta(seconds=lease_seconds),attempt=self.attempt+1,last_error=None)

    def cancelled(self, now):
        if self.state==FactoryState.PROCESSING: raise ValueError('factory_run_processing_cannot_cancel_without_worker_ack')
        return replace(self,state=FactoryState.CANCELLED,updated_at=now,completed_at=now,lease_owner=None,lease_expires_at=None)
@dataclass(frozen=True, slots=True)
class FactoryAsset:
    id:str; run_id:str; kind:AssetKind; ordinal:int; title:str; payload_json:str; content_sha256:str; confidence:float; status:str; created_at:datetime
@dataclass(frozen=True, slots=True)
class EvidenceLink:
    id:str; run_id:str; asset_id:str; source_document_id:str; page_start:int; page_end:int; quote:str; quote_sha256:str; created_at:datetime
@dataclass(frozen=True, slots=True)
class QualityGate:
    id:str; run_id:str; code:str; severity:GateSeverity; passed:bool; detail:str; created_at:datetime
