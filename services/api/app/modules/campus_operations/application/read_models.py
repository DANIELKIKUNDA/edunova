"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AttendanceRecordView:
    id: Any
    institution_id: Any
    attendance_session_id: Any
    student_account_id: Any
    status: Any
    recorded_at: Any
    method: Any
    device_id: Any
    risk_score: Any
    review: Any
    evidence: Any
    row_version: Any
    updated_at: Any


@dataclass(frozen=True)
class AttendanceSessionView:
    id: Any
    institution_id: Any
    teaching_session_id: Any
    offering_id: Any
    state: Any
    opens_at: Any
    closes_at: Any
    qr_epoch: Any
    row_version: Any
    created_by: Any
    created_at: Any
    updated_at: Any


@dataclass(frozen=True)
class CalendarEventView:
    id: Any
    institution_id: Any
    offering_id: Any
    cohort_id: Any
    kind: Any
    title: Any
    details: Any
    starts_at: Any
    ends_at: Any
    location: Any
    state: Any
    source_ref: Any
    registration_capacity: Any
    row_version: Any
    created_by: Any
    created_at: Any
    updated_at: Any
