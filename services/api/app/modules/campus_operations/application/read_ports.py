"""What other contexts may ask about attendance."""
from typing import Protocol

from app.modules.campus_operations.application.read_models import AttendanceRecordView


class AttendanceReads(Protocol):
    def closed_session_ids(self, institution_id: str, offering_id: str | None = None) -> tuple[str, ...]: ...

    def records(self, institution_id: str, session_ids, accounts=None) -> tuple[AttendanceRecordView, ...]: ...
