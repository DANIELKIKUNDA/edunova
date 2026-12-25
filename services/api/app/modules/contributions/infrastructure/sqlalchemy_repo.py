from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, select, text, update
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.domain.labels import label_key
from app.modules.contributions.domain.model import PaperFile, PaperKind, PaperState, SharedPaper
from app.shared.infrastructure.database import Base

LIVE = text("state <> 'rejected'")


class SharedPaperRow(Base):
    __tablename__ = "shared_papers"
    __table_args__ = (
        Index("ux_shared_papers_live_checksum", "checksum", unique=True, sqlite_where=LIVE, postgresql_where=LIVE),
        Index("ix_shared_papers_promotion", "state", "program_key", "level_key"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    contributor_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(240))
    course_label: Mapped[str] = mapped_column(String(160))
    program: Mapped[str] = mapped_column(String(160))
    level: Mapped[str] = mapped_column(String(160))
    program_key: Mapped[str] = mapped_column(String(160), default="")
    level_key: Mapped[str] = mapped_column(String(160), default="")
    academic_year: Mapped[str] = mapped_column(String(40))
    checksum: Mapped[str] = mapped_column(String(64))
    mime_type: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(Integer)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(16))
    reviewer_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    review_note: Mapped[str] = mapped_column(Text, default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer)


def _utc(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value and value.tzinfo is None else value


def _values(p: SharedPaper) -> dict:
    return dict(contributor_id=p.contributor_id, kind=p.kind.value, title=p.title, course_label=p.course_label,
                program=p.program, level=p.level,
                program_key=label_key(p.program), level_key=label_key(p.level), academic_year=p.academic_year, checksum=p.file.checksum,
                mime_type=p.file.mime_type, size_bytes=p.file.size_bytes, submitted_at=p.submitted_at,
                state=p.state.value, reviewer_id=p.reviewer_id, review_note=p.review_note,
                reviewed_at=p.reviewed_at, row_version=p.row_version)


def _paper(r: SharedPaperRow) -> SharedPaper:
    return SharedPaper(r.id, r.contributor_id, PaperKind(r.kind), r.title, r.course_label, r.program, r.level,
                       r.academic_year, PaperFile(r.checksum, r.mime_type, r.size_bytes), _utc(r.submitted_at),
                       PaperState(r.state), r.reviewer_id, r.review_note, _utc(r.reviewed_at), r.row_version)


class SqlAlchemyPaperRepository:
    def __init__(self, sessions) -> None:
        self.sessions = sessions

    def add(self, paper: SharedPaper) -> None:
        with self.sessions() as s:
            s.add(SharedPaperRow(id=paper.id, **_values(paper)))
            s.commit()

    def update(self, paper: SharedPaper, *, expected_version: int) -> None:
        with self.sessions() as s:
            changed = s.execute(update(SharedPaperRow).where(
                SharedPaperRow.id == paper.id, SharedPaperRow.row_version == expected_version
            ).values(**_values(paper))).rowcount
            if changed != 1:
                raise ValueError("paper_concurrent_modification")
            s.commit()

    def get(self, paper_id: str) -> SharedPaper | None:
        with self.sessions() as s:
            row = s.get(SharedPaperRow, paper_id)
            return _paper(row) if row else None

    def find_live_by_checksum(self, checksum: str) -> SharedPaper | None:
        with self.sessions() as s:
            row = s.scalars(select(SharedPaperRow).where(
                SharedPaperRow.checksum == checksum, SharedPaperRow.state != PaperState.REJECTED.value)).first()
            return _paper(row) if row else None

    def list(self, *, state=None, contributor_id=None, program=None, level=None, limit=50, offset=0):
        wanted = {SharedPaperRow.state: state.value if state else None, SharedPaperRow.contributor_id: contributor_id,
                  SharedPaperRow.program_key: None if program is None else label_key(program),
                  SharedPaperRow.level_key: None if level is None else label_key(level)}
        statement = select(SharedPaperRow).where(*(column == value for column, value in wanted.items() if value is not None))
        with self.sessions() as s:
            rows = s.scalars(statement.order_by(SharedPaperRow.submitted_at.desc()).offset(offset).limit(limit))
            return tuple(_paper(r) for r in rows)
