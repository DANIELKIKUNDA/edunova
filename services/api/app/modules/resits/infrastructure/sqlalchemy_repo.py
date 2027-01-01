from __future__ import annotations

from dataclasses import asdict, fields
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, UniqueConstraint, select, update
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.resits.domain.model import KeptMark, ResitCourse, ResitEntry, ResitSession
from app.shared.infrastructure.database import Base


class ResitSessionRow(Base):
    __tablename__ = 'resit_sessions'
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(64), index=True)
    jury_session_id: Mapped[str] = mapped_column(String(64), unique=True)
    cohort_id: Mapped[str] = mapped_column(String(64), index=True)
    academic_year_id: Mapped[str] = mapped_column(String(64))
    semesters: Mapped[str] = mapped_column(String(400))
    name: Mapped[str] = mapped_column(String(160))
    sitting: Mapped[int] = mapped_column(Integer)
    pass_mark: Mapped[float] = mapped_column(Float)
    kept_mark: Mapped[str] = mapped_column(String(16))
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ResitCourseRow(Base):
    __tablename__ = 'resit_courses'
    __table_args__ = (UniqueConstraint('session_id', 'curriculum_course_id', 'offering_id', name='uq_resit_course'),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    institution_id: Mapped[str] = mapped_column(String(64), index=True)
    curriculum_course_id: Mapped[str] = mapped_column(String(64))
    offering_id: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(320))
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    room: Mapped[str | None] = mapped_column(String(160), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer)


class ResitEntryRow(Base):
    __tablename__ = 'resit_entries'
    __table_args__ = (UniqueConstraint('course_id', 'course_registration_id', name='uq_resit_entry'),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    course_id: Mapped[str] = mapped_column(String(64), index=True)
    student_id: Mapped[str] = mapped_column(String(64), index=True)
    student_account_id: Mapped[str] = mapped_column(String(64))
    course_registration_id: Mapped[str] = mapped_column(String(64))
    first_mark: Mapped[float] = mapped_column(Float)
    obtained: Mapped[float | None] = mapped_column(Float, nullable=True)
    absent: Mapped[bool] = mapped_column(Boolean, default=False)
    entered_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def _read(model, row, **changed):
    values = {f.name: getattr(row, f.name) for f in fields(model)} | changed
    return model(**{k: v.replace(tzinfo=UTC) if isinstance(v, datetime) and not v.tzinfo else v for k, v in values.items()})


def _session(row):
    return _read(ResitSession, row, kept_mark=KeptMark(row.kept_mark),
                 semesters=tuple(int(x) for x in row.semesters.split(',') if x))


class SqlResitRepository:
    def __init__(self, sessions):
        self.sf = sessions

    def _all(self, make, query):
        with self.sf() as s:
            return tuple(make(r) for r in s.scalars(query).all())

    def session(self, institution_id, id):
        return next(iter(self._all(_session, select(ResitSessionRow).where(
            ResitSessionRow.id == id, ResitSessionRow.institution_id == institution_id))), None)

    def of_jury(self, jury_session_id):
        return next(iter(self._all(_session, select(ResitSessionRow).where(
            ResitSessionRow.jury_session_id == jury_session_id))), None)

    def sessions(self, institution_id):
        return self._all(_session, select(ResitSessionRow).where(
            ResitSessionRow.institution_id == institution_id).order_by(ResitSessionRow.created_at.desc(), ResitSessionRow.id))

    def courses(self, session_id):
        return self._all(lambda r: _read(ResitCourse, r), select(ResitCourseRow).where(
            ResitCourseRow.session_id == session_id).order_by(ResitCourseRow.title, ResitCourseRow.id))

    def course(self, institution_id, id):
        return self._course(institution_id, id)

    def course_for_update(self, institution_id, id):
        """Marks and publication of one sheet follow each other, never overlap."""
        return self._course(institution_id, id, lock=True)

    def _course(self, institution_id, id, lock=False):
        query = select(ResitCourseRow).where(ResitCourseRow.id == id, ResitCourseRow.institution_id == institution_id)
        return next(iter(self._all(lambda r: _read(ResitCourse, r), query.with_for_update() if lock else query)), None)

    def entries(self, course_id):
        return self._all(lambda r: _read(ResitEntry, r), select(ResitEntryRow).where(
            ResitEntryRow.course_id == course_id).order_by(ResitEntryRow.id))

    def of_student(self, student_id):
        """(session, course, entry), the most recent session first."""
        with self.sf() as s:
            rows = s.execute(select(ResitSessionRow, ResitCourseRow, ResitEntryRow).join(
                ResitCourseRow, ResitCourseRow.session_id == ResitSessionRow.id).join(
                ResitEntryRow, ResitEntryRow.course_id == ResitCourseRow.id).where(
                ResitEntryRow.student_id == student_id).order_by(ResitSessionRow.created_at.desc(), ResitCourseRow.title)).all()
            return tuple((_session(a), _read(ResitCourse, b), _read(ResitEntry, c)) for a, b, c in rows)

    def _add(self, rows):
        with self.sf() as s:
            s.add_all(rows)
            s.commit()

    def add_session(self, x):
        self._add([ResitSessionRow(**{**asdict(x), 'kept_mark': x.kept_mark.value,
                                      'semesters': ','.join(map(str, x.semesters))})])

    def add_courses(self, courses):
        self._add([ResitCourseRow(**asdict(x)) for x in courses])

    def add_entries(self, entries):
        self._add([ResitEntryRow(**asdict(x)) for x in entries])

    def _update(self, row, x):
        with self.sf() as s:
            done = s.execute(update(row).where(row.id == x.id, row.row_version == x.row_version - 1).values(**asdict(x)))
            if done.rowcount != 1:
                s.rollback()
                raise ValueError('resit_concurrent_modification')
            s.commit()

    def update_course(self, x):
        self._update(ResitCourseRow, x)

    def update_entry(self, x):
        self._update(ResitEntryRow, x)
