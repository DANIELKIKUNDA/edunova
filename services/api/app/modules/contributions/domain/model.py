"""A paper (quiz, exam, practical) a student offers to the promotion.

It stays invisible to other students until the EduNova team has approved it.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

MAX_PAPER_BYTES = 20 * 1024 * 1024
MAX_TITLE_CHARS = 240
MAX_LABEL_CHARS = 160


class PaperKind(StrEnum):
    INTERROGATION = "interrogation"
    EXAM = "examen"
    PRACTICAL = "tp"
    TUTORIAL = "td"


class PaperState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class PaperFile:
    checksum: str
    mime_type: str
    size_bytes: int

    def __post_init__(self) -> None:
        if self.size_bytes > MAX_PAPER_BYTES:
            raise ValueError("paper_too_large")


def promotion_key(label: str) -> str:
    """Students type their promotion by hand: "Médecine / Bac 1" is "medecine / bac1"."""
    plain = unicodedata.normalize("NFKD", label)
    return "".join(c for c in plain.casefold() if c.isalnum())


def already_offered(existing: SharedPaper, account_id: str) -> SharedPaper:
    """The same file is offered once: its contributor gets it back, anyone else is told."""
    if existing.contributor_id != account_id:
        raise ValueError("paper_already_shared")
    return existing


@dataclass(frozen=True, slots=True)
class SharedPaper:
    id: str
    contributor_id: str
    kind: PaperKind
    title: str
    course_label: str
    program: str
    level: str
    academic_year: str
    file: PaperFile
    submitted_at: datetime
    state: PaperState = PaperState.PENDING
    reviewer_id: str | None = None
    review_note: str = ""
    reviewed_at: datetime | None = None
    row_version: int = 1

    def __post_init__(self) -> None:
        if not self.title or len(self.title) > MAX_TITLE_CHARS:
            raise ValueError("paper_title_invalid")
        for value in (self.course_label, self.program, self.level):
            if not value or len(value) > MAX_LABEL_CHARS:
                raise ValueError("paper_course_and_promotion_required")

    def is_visible_to(self, account_id: str) -> bool:
        return self.state == PaperState.APPROVED or self.contributor_id == account_id

    def _decide(self, reviewer_id: str, now: datetime, state: PaperState, note: str) -> SharedPaper:
        if self.state != PaperState.PENDING:
            raise ValueError("paper_already_reviewed")
        if reviewer_id == self.contributor_id:
            raise ValueError("paper_self_review_forbidden")
        return replace(self, state=state, reviewer_id=reviewer_id, review_note=note.strip(),
                       reviewed_at=now, row_version=self.row_version + 1)

    def approve(self, reviewer_id: str, now: datetime, *, personal_data_removed: bool, note: str = "") -> SharedPaper:
        if not personal_data_removed:
            raise ValueError("paper_personal_data_must_be_removed")
        return self._decide(reviewer_id, now, PaperState.APPROVED, note)

    def reject(self, reviewer_id: str, now: datetime, *, note: str) -> SharedPaper:
        if not note.strip():
            raise ValueError("paper_rejection_reason_required")
        return self._decide(reviewer_id, now, PaperState.REJECTED, note)

    def with_cleaned_file(self, file: PaperFile) -> SharedPaper:
        """The team hides a name or a mark before approving."""
        if self.state != PaperState.PENDING:
            raise ValueError("paper_already_reviewed")
        return replace(self, file=file, row_version=self.row_version + 1)
