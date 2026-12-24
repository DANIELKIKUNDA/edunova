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
