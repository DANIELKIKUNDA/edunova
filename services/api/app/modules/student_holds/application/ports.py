from __future__ import annotations

from typing import Any, Protocol

from app.modules.student_holds.application.contracts import Process


class StudentHolds(Protocol):
    """Asked by the other contexts before they start a process for a student."""
    def ensure_clear(self, institution_id: str, student_id: str, process: Process) -> None: ...
    def ensure_account_clear(self, institution_id: str, account_id: str, process: Process) -> None: ...


class StudentFiles(Protocol):
    def file(self, institution_id: str, student_id: str) -> Any | None: ...
    def file_of_account(self, institution_id: str, account_id: str) -> Any | None: ...


class Balances(Protocol):
    def balances(self, institution_id: str, student_id: str, today) -> tuple: ...


class LateLoans(Protocol):
    def late_loans(self, institution_id: str, account_id: str, now) -> int: ...
