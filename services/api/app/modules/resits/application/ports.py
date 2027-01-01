from __future__ import annotations

from typing import Protocol

from app.modules.jury.application.read_models import OwedCourses, RetakeSession


class Retakes(Protocol):
    """What the jury says must be taken again."""
    def scope(self, institution_id: str, session_id: str) -> str: ...
    def of_session(self, institution_id: str, session_id: str) -> RetakeSession: ...
    def owed(self, institution_id: str, student_id: str) -> tuple[OwedCourses, ...]: ...


class Results(Protocol):
    """Where a published mark becomes official."""
    def record_resit_result(self, actor_id, institution_id, student_id, course_registration_id, *, attempt, source_id,
                            obtained_percent, percent, passed): ...
