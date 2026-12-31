from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
import json
from .ai_policy import AI_ERRORS_REQUIRE_MANUAL_RETRY, REMOTE_AI_PIPELINE, FactoryAiError

class FactoryState(StrEnum):
    QUEUED='queued'; PROCESSING='processing'; READY_FOR_REVIEW='ready_for_review'; FAILED='failed'; CANCELLED='cancelled'
class AssetKind(StrEnum):
    OUTLINE='outline'; SUMMARY_EXPRESS='summary_express'; SUMMARY_DETAILED='summary_detailed'; FLASHCARD='flashcard'; QUIZ='quiz'; EXERCISE='exercise'; RAG_CHUNK='rag_chunk'; CONCEPT='concept'; COMPLEMENT='complement'
class GateSeverity(StrEnum):
    BLOCKING='blocking'; WARNING='warning'; INFO='info'

# A claim on a run expires after the lease; a run is retried a limited number of times.
DEFAULT_LEASE_SECONDS=300
DEFAULT_MAX_ATTEMPTS=3
PROCESSABLE_STATES=frozenset({FactoryState.QUEUED,FactoryState.FAILED})
# Cancelling such a run changes nothing.
SETTLED_STATES=frozenset({FactoryState.READY_FOR_REVIEW,FactoryState.CANCELLED})
# How many runs a list or a worker pass looks at.
RUN_LIST_LIMIT=100
WORKER_SCAN_LIMIT=200

DEFAULT_ASSETS=('outline','summary_express','summary_detailed','flashcard','quiz','rag_chunk','concept')

# Written exercises need a writer; the deterministic baseline has none to offer.
AUTHORED_DEFAULT_ASSETS=DEFAULT_ASSETS+('exercise',)

def planned_assets(requested):
    """Requested families, deduplicated and ordered; only known kinds can be produced."""
    assets=tuple(sorted(set(requested or DEFAULT_ASSETS))); invalid=set(assets)-{x.value for x in AssetKind}
    if invalid: raise ValueError('unsupported_factory_asset')
    return assets

@dataclass(frozen=True, slots=True)
class FactoryRun:
    id:str; ingestion_document_id:str; editorial_item_id:str|None; requested_by:str; state:FactoryState; pipeline_version:str; prompt_version:str; source_sha256:str; academic_context_json:str; requested_assets_json:str; created_at:datetime; updated_at:datetime; started_at:datetime|None=None; completed_at:datetime|None=None; lease_owner:str|None=None; lease_expires_at:datetime|None=None; attempt:int=0; max_attempts:int=DEFAULT_MAX_ATTEMPTS; last_error:str|None=None; quality_score:int|None=None

    @property
    def awaits_processing(self):
        return (self.state in PROCESSABLE_STATES and self.attempt<self.max_attempts
                and self.last_error not in AI_ERRORS_REQUIRE_MANUAL_RETRY)

    def lease_lapsed(self, now):
        """The worker that claimed this run has gone silent."""
        return self.state==FactoryState.PROCESSING and (self.lease_expires_at is None or self.lease_expires_at<=now)

    def awaits_reclaim(self, now):
        # A lost remote worker may already have spent its credits. Require a
        # deliberate operator retry, not a silent second round of paid calls.
        return (self.pipeline_version != REMOTE_AI_PIPELINE and self.lease_lapsed(now)
                and self.attempt<self.max_attempts)

    def ensure_current_claim(self, current, now):
        if (current is None or current.state != FactoryState.PROCESSING
                or current.lease_owner != self.lease_owner or current.attempt != self.attempt
                or current.lease_lapsed(now)):
            raise FactoryAiError("factory_ai_lease_lost")

    @property
    def is_ready_for_review(self):
        return self.state==FactoryState.READY_FOR_REVIEW

    @property
    def medical_authorization(self):
        try:
            value=json.loads(self.academic_context_json)
            return value.get("remote_medical_consent")
        except (ValueError,TypeError,AttributeError):
            return None

    @property
    def remote_medical_draft(self):
        if self.pipeline_version != REMOTE_AI_PIPELINE:
            return False
        try:
            context=json.loads(self.academic_context_json)
            return context.get("risk") in {"medical","high_stakes"} or "remote_medical_consent" in context
        except (ValueError,TypeError,AttributeError):
            return True  # unknown source classification cannot authorize release

    def ensure_releasable(self):
        """Students only ever receive material that finished its checks."""
        if self.remote_medical_draft: raise FactoryAiError('factory_ai_medical_draft_only')
        if not self.is_ready_for_review: raise ValueError('factory_run_not_releasable')
        if not self.editorial_item_id: raise ValueError('factory_run_without_course')

    @property
    def is_past_cancelling(self):
        return self.state in SETTLED_STATES

    def claimed(self, actor_id, now, lease_seconds):
        """A queued, failed or abandoned run can be taken, while attempts remain."""
        if self.state not in PROCESSABLE_STATES and not self.lease_lapsed(now): raise ValueError('factory_run_not_processable')
        if self.attempt>=self.max_attempts: raise ValueError('factory_run_attempts_exhausted')
        return replace(self,state=FactoryState.PROCESSING,started_at=self.started_at or now,updated_at=now,lease_owner=actor_id,lease_expires_at=now+timedelta(seconds=lease_seconds),attempt=self.attempt+1,last_error=None)

    def cancelled(self, now):
        if self.state==FactoryState.PROCESSING and not self.lease_lapsed(now): raise ValueError('factory_run_processing_cannot_cancel_without_worker_ack')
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
