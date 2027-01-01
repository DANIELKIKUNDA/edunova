"""Ingestion rules that span several objects, or an object that may be missing."""
from __future__ import annotations

from .model import BatchDefaults, DocumentState, IngestionDocument, IngestionJob, JobState

MAX_BUNDLE_PAGES = 100
# Editorial role (its string value) that may do anything in ingestion.
SUPERVISING_ROLE = "owner"


def may_act_in_ingestion(role, required_roles) -> bool:
    return role in required_roles or role == SUPERVISING_ROLE


def ensure_image_bundle_size(files) -> None:
    if not files:
        raise ValueError("image_bundle_empty")
    if len(files) > MAX_BUNDLE_PAGES:
        raise ValueError("image_bundle_page_limit_exceeded")


def launchable_documents(documents) -> tuple[list[IngestionDocument], list[IngestionDocument]]:
    """Returns (manifest documents, documents still to process); a batch needs at least one."""
    valid = [d for d in documents if d.state in {DocumentState.ACCEPTED, DocumentState.SUCCEEDED}]
    if not valid:
        raise ValueError("batch_has_no_accepted_documents")
    return valid, [d for d in valid if d.state == DocumentState.ACCEPTED]


def ensure_leased_by(job: IngestionJob | None, worker_id: str) -> None:
    """Only the worker holding the lease may complete or fail a job."""
    if not job or job.state != JobState.LEASED or job.lease_owner != worker_id:
        raise ValueError("job_not_leased_by_worker")


def ensure_dead_letter(job: IngestionJob | None) -> None:
    if not job or not job.is_dead_lettered:
        raise ValueError("dead_letter_job_required")


def ensure_same_source_context(defaults: BatchDefaults, existing: tuple) -> None:
    """A source already in the Studio cannot be re-ingested under another academic or rights context.

    `existing` lists the same fields as they are recorded on the editorial item.
    """
    expected = (defaults.content_kind, defaults.faculty_domain, defaults.program, defaults.level,
                defaults.semester, defaults.risk, defaults.rights_status)
    if existing != expected:
        raise ValueError("duplicate_source_context_mismatch")


def source_ocr_confidence(quality) -> float | None:
    """An OCR confidence is only recorded for a source that actually went through OCR."""
    return quality.mean_ocr_confidence if (quality.pages_ocr or quality.pages_hybrid) else None
