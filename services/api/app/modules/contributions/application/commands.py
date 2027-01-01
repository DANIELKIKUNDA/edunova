"""Write side of contributions: each command is one transaction."""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app.shared.application.ports.unit_of_work import transactional

from ..domain.model import PaperFile, PaperKind, SharedPaper, already_offered
from .ports import FileStore, Inspector, PaperRepository, Scanner
from .queries import ContributionQueries, file_key


class ContributionCommands:
    def __init__(self, queries: ContributionQueries, unit_of_work, *, repo: PaperRepository,
                 storage: FileStore, scanner: Scanner, inspector: Inspector,
                 now=lambda: datetime.now(UTC), audit=None) -> None:
        self.queries, self.unit_of_work, self.repo = queries, unit_of_work, repo
        self.storage, self.scanner, self.inspector = storage, scanner, inspector
        self.now, self.audit = now, audit

    def _checked(self, payload: bytes, filename: str, mime_type: str | None) -> PaperFile:
        report = self.inspector.inspect(payload, filename=filename, declared_mime_type=mime_type)
        self.scanner.scan(payload, filename=filename)
        return PaperFile(report.checksum_sha256, report.detected_mime_type, report.size_bytes)

    def _trace(self, actor_id: str, action: str, paper: SharedPaper) -> None:
        if self.audit:
            self.audit.record(actor_id=actor_id, action=action, target_type="shared_paper",
                              target_id=paper.id, metadata={"state": paper.state.value})

    @transactional
    def share(self, account_id: str, *, kind: PaperKind, title: str, course_label: str, program: str,
              level: str, academic_year: str, filename: str, payload: bytes,
              mime_type: str | None = None) -> SharedPaper:
        file = self._checked(payload, filename, mime_type)
        existing = self.repo.find_live_by_checksum(file.checksum)
        if existing:
            return already_offered(existing, account_id)
        paper = SharedPaper(uuid4().hex, account_id, PaperKind(kind), title.strip(), course_label.strip(),
                            program.strip(), level.strip(), academic_year.strip(), file, self.now())
        self.storage.put(file_key(paper), payload, content_type=file.mime_type)
        self.repo.add(paper)
        self._trace(account_id, "contributions.paper.shared", paper)
        return paper

    @transactional
    def clean(self, actor_id: str, paper_id: str, *, filename: str, payload: bytes,
              mime_type: str | None = None) -> SharedPaper:
        self.queries.reviewer(actor_id)
        paper = self.queries.paper(paper_id)
        cleaned = paper.with_cleaned_file(self._checked(payload, filename, mime_type))
        self.storage.put(file_key(cleaned), payload, content_type=cleaned.file.mime_type)
        self.repo.update(cleaned, expected_version=paper.row_version)
        self._trace(actor_id, "contributions.paper.cleaned", cleaned)
        return cleaned

    @transactional
    def approve(self, actor_id: str, paper_id: str, *, personal_data_removed: bool,
                expected_version: int, note: str = "") -> SharedPaper:
        self.queries.reviewer(actor_id)
        approved = self.queries.paper(paper_id).approve(
            actor_id, self.now(), personal_data_removed=personal_data_removed, note=note)
        self.repo.update(approved, expected_version=expected_version)
        self._trace(actor_id, "contributions.paper.approved", approved)
        return approved

    @transactional
    def reject(self, actor_id: str, paper_id: str, *, note: str, expected_version: int) -> SharedPaper:
        self.queries.reviewer(actor_id)
        rejected = self.queries.paper(paper_id).reject(actor_id, self.now(), note=note)
        self.repo.update(rejected, expected_version=expected_version)
        self._trace(actor_id, "contributions.paper.rejected", rejected)
        return rejected
