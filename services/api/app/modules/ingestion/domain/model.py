from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum


class BatchState(StrEnum):
    DRAFT = "draft"
    RUNNING = "running"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    CANCELLED = "cancelled"


class DocumentState(StrEnum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    QUEUED = "queued"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"
    CANCELLED = "cancelled"


class JobState(StrEnum):
    PENDING = "pending"
    RETRY = "retry"
    LEASED = "leased"
    SUCCEEDED = "succeeded"
    DEAD_LETTER = "dead_letter"
    CANCELLED = "cancelled"


class PreflightStatus(StrEnum):
    PASSED = "passed"
    REJECTED = "rejected"


DEFAULT_PENDING_SLA_MINUTES = 30
MIN_JOB_PRIORITY = 0
MAX_JOB_PRIORITY = 100


def clamp_priority(priority: int) -> int:
    return max(MIN_JOB_PRIORITY, min(priority, MAX_JOB_PRIORITY))


def age_seconds(since: datetime | None, now: Callable[[], datetime]) -> int | None:
    """`now` is only asked when there is something to date."""
    return max(0, int((now() - since).total_seconds())) if since else None


def pending_sla_breached(oldest_pending_seconds: int | None, sla_minutes: int) -> bool:
    return bool(oldest_pending_seconds is not None and oldest_pending_seconds > sla_minutes * 60)


def throughput_per_hour(completed_jobs) -> float:
    """Jobs finished per hour since the first was created, over at least one hour."""
    if not completed_jobs:
        return 0.0
    span = max(1.0, (max(j.completed_at for j in completed_jobs) - min(j.created_at for j in completed_jobs)).total_seconds() / 3600)
    return round(len(completed_jobs) / span, 2)


def success_rate(succeeded: int, dead_lettered: int) -> float:
    """Share of the terminal documents that succeeded."""
    terminal = succeeded + dead_lettered
    return round(succeeded / terminal, 4) if terminal else 0.0


def settled_batch_state(jobs, documents: Callable[[], tuple]) -> BatchState | None:
    """None while a job is still to run; errors are dead-lettered jobs or rejected documents."""
    if any(j.is_unfinished for j in jobs):
        return None
    docs = documents()
    failed = (any(j.state == JobState.DEAD_LETTER for j in jobs)
              or any(d.state == DocumentState.REJECTED for d in docs))
    return BatchState.COMPLETED_WITH_ERRORS if failed else BatchState.COMPLETED


@dataclass(frozen=True, slots=True)
class BatchDefaults:
    content_kind: str
    faculty_domain: str
    program: str
    level: str
    semester: str | None
    risk: str
    rights_status: str
    rights_note: str = ""


@dataclass(frozen=True, slots=True)
class IngestionBatch:
    id: str
    name: str
    created_by: str
    state: BatchState
    defaults: BatchDefaults
    manifest_version: int
    manifest_sha256: str | None
    created_at: datetime
    updated_at: datetime
    frozen_at: datetime | None = None
    cancelled_at: datetime | None = None
    manifest_json: str | None = None

    @staticmethod
    def draft(id: str, name: str, created_by: str, defaults: BatchDefaults, now: datetime) -> IngestionBatch:
        if len(name.strip()) < 3:
            raise ValueError("batch_name_too_short")
        return IngestionBatch(id, name.strip(), created_by, BatchState.DRAFT, defaults, 1, None, now, now)

    @property
    def is_draft(self) -> bool:
        return self.state == BatchState.DRAFT

    @property
    def is_cancelled(self) -> bool:
        return self.state == BatchState.CANCELLED

    @property
    def is_completed(self) -> bool:
        return self.state in {BatchState.COMPLETED_WITH_ERRORS, BatchState.COMPLETED}

    @property
    def is_closed(self) -> bool:
        """Completed or cancelled: nothing left to cancel."""
        return self.is_completed or self.is_cancelled

    def ensure_manifest_open(self) -> None:
        """Files can be added or removed only before the batch is launched."""
        if not self.is_draft:
            raise ValueError("batch_manifest_frozen")

    def ensure_room_for_file(self, document_count: int, max_files: int) -> None:
        if document_count >= max_files:
            raise ValueError("batch_file_limit_exceeded")

    def ensure_manifest_frozen(self) -> None:
        if not self.manifest_sha256 or not self.manifest_json:
            raise ValueError("batch_manifest_not_frozen")


@dataclass(frozen=True, slots=True)
class IngestionDocument:
    id: str
    batch_id: str
    idempotency_key: str
    filename: str
    declared_mime_type: str | None
    detected_mime_type: str
    size_bytes: int
    checksum_sha256: str
    storage_key: str | None
    page_count: int | None
    width_px: int | None
    height_px: int | None
    state: DocumentState
    preflight_status: PreflightStatus
    rejection_code: str | None
    duplicate_of_document_id: str | None
    created_at: datetime
    updated_at: datetime
    editorial_item_id: str | None = None

    @property
    def is_processing(self) -> bool:
        return self.state == DocumentState.PROCESSING

    @property
    def is_cancellable(self) -> bool:
        return self.state in {DocumentState.ACCEPTED, DocumentState.QUEUED}

    def ensure_in_batch(self, batch_id: str) -> None:
        if self.batch_id != batch_id:
            raise ValueError("document_not_in_batch")

    def ensure_stored(self) -> None:
        if not self.storage_key:
            raise ValueError("document_has_no_storage")


@dataclass(frozen=True, slots=True)
class IngestionJob:
    id: str
    batch_id: str
    document_id: str
    state: JobState
    priority: int
    attempt: int
    max_attempts: int
    next_run_at: datetime
    lease_owner: str | None
    lease_expires_at: datetime | None
    heartbeat_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime

    @property
    def is_waiting(self) -> bool:
        """Queued for a worker, and therefore still cancellable."""
        return self.state in {JobState.PENDING, JobState.RETRY}

    @property
    def awaits_retry(self) -> bool:
        return self.state == JobState.RETRY

    @property
    def is_succeeded(self) -> bool:
        return self.state == JobState.SUCCEEDED

    @property
    def is_dead_lettered(self) -> bool:
        return self.state == JobState.DEAD_LETTER

    @property
    def is_unfinished(self) -> bool:
        return self.is_waiting or self.state == JobState.LEASED

    @property
    def was_released_by_lease_expiry(self) -> bool:
        return self.last_error == "worker_lease_expired" and self.state in {JobState.RETRY, JobState.DEAD_LETTER}

    @property
    def attempts_exhausted(self) -> bool:
        return self.attempt >= self.max_attempts

    def claimed(self, worker_id: str, now: datetime, lease_seconds: int) -> IngestionJob:
        """A lease counts as one attempt; the first one dates the start."""
        return replace(self, state=JobState.LEASED, lease_owner=worker_id,
                       lease_expires_at=now + timedelta(seconds=lease_seconds), heartbeat_at=now,
                       started_at=self.started_at or now, attempt=self.attempt + 1, updated_at=now)

    def lease_expired(self, now: datetime) -> IngestionJob:
        """A silent worker loses its job: retried at once, or dead-lettered when attempts run out."""
        return replace(self, state=JobState.DEAD_LETTER if self.attempts_exhausted else JobState.RETRY,
                       lease_owner=None, lease_expires_at=None, heartbeat_at=None, next_run_at=now,
                       updated_at=now, last_error="worker_lease_expired")

    def failed(self, error: str, now: datetime) -> IngestionJob:
        """Retry with exponential backoff (30 s doubling, 30 min cap) until attempts run out."""
        exhausted = self.attempts_exhausted
        delay = min(1800, 30 * (2 ** max(0, self.attempt - 1)))
        return replace(self, state=JobState.DEAD_LETTER if exhausted else JobState.RETRY, lease_owner=None,
                       lease_expires_at=None, heartbeat_at=None, next_run_at=now + timedelta(seconds=delay),
                       last_error=error[:4000], completed_at=now if exhausted else None, updated_at=now)


@dataclass(frozen=True, slots=True)
class IngestionResult:
    id: str
    batch_id: str
    document_id: str
    job_id: str
    artifact_key: str
    artifact_sha256: str
    pipeline_version: str
    page_count: int
    sections_count: int
    chunks_count: int
    questions_count: int
    mean_ocr_confidence: float | None
    usable_text_ratio: float
    warnings: tuple[str, ...]
    needs_human_verification: bool
    editorial_item_id: str | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class PreflightReport:
    detected_mime_type: str
    size_bytes: int
    checksum_sha256: str
    page_count: int | None = None
    width_px: int | None = None
    height_px: int | None = None
    warnings: tuple[str, ...] = ()

    def ensure_image(self) -> None:
        """Only images can be assembled into a scanned bundle."""
        if not self.detected_mime_type.startswith("image/"):
            raise ValueError("image_bundle_requires_images")


@dataclass(frozen=True, slots=True)
class PreflightPolicy:
    max_file_bytes: int = 80 * 1024 * 1024
    max_pdf_pages: int = 600
    max_image_pixels: int = 70_000_000
    allowed_mime_types: tuple[str, ...] = (
        "application/pdf",
        "image/jpeg",
        "image/png",
        "image/webp",
    )

    def ensure_acceptable_size(self, payload: bytes) -> None:
        if not payload:
            raise ValueError("empty_file")
        if len(payload) > self.max_file_bytes:
            raise ValueError("file_too_large")

    def ensure_accepted_type(self, detected: str, declared: str | None) -> None:
        """The signature must be allowed and must not contradict the declared type."""
        if detected not in self.allowed_mime_types:
            raise ValueError("unsupported_file_signature")
        if declared and declared not in {detected, "application/octet-stream"}:
            raise ValueError("declared_mime_mismatch")

    def ensure_pdf_not_encrypted(self, needs_password: bool) -> None:
        if needs_password:
            raise ValueError("encrypted_pdf_not_supported")

    def ensure_pdf_page_count(self, pages: int) -> None:
        if pages <= 0:
            raise ValueError("empty_pdf")
        if pages > self.max_pdf_pages:
            raise ValueError("pdf_page_limit_exceeded")

    def ensure_image_dimensions(self, width: int, height: int) -> None:
        if width <= 0 or height <= 0:
            raise ValueError("invalid_image_dimensions")
        if width * height > self.max_image_pixels:
            raise ValueError("image_pixel_limit_exceeded")


@dataclass(frozen=True, slots=True)
class BatchMetrics:
    total_documents: int = 0
    accepted: int = 0
    rejected: int = 0
    queued: int = 0
    processing: int = 0
    succeeded: int = 0
    failed: int = 0
    dead_letter: int = 0
    cancelled: int = 0
    oldest_pending_seconds: int | None = None
    throughput_per_hour: float = 0.0
    success_rate: float = 0.0
    warnings: tuple[str, ...] = field(default_factory=tuple)
