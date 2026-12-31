from __future__ import annotations

from typing import Protocol

from app.modules.student_holds.application.contracts import Process


class StudentHolds(Protocol):
    """Asked by the other contexts before they start a process for a student."""
    def ensure_clear(self, institution_id: str, student_id: str, process: Process) -> None: ...
