from __future__ import annotations

from dataclasses import asdict, fields
from datetime import UTC, date, datetime

from sqlalchemy import Date, DateTime, Float, Index, Integer, String, UniqueConstraint, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.graduation.domain.model import Award, AwardState, Grade, PriorCredits
from app.shared.infrastructure.database import Base

_STANDS = text("state = 'conferred'")


class DegreeAwardRow(Base):
    __tablename__ = 'degree_awards'
    __table_args__ = (
        UniqueConstraint('institution_id', 'register_year', 'register_rank', name='uq_degree_register'),
        Index('uq_degree_standing_cycle', 'student_id', 'cycle', unique=True, postgresql_where=_STANDS, sqlite_where=_STANDS))
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(64), index=True)
    student_id: Mapped[str] = mapped_column(String(64), index=True)
    program_unit_id: Mapped[str] = mapped_column(String(64))
    cohort_id: Mapped[str] = mapped_column(String(64))
    academic_year_id: Mapped[str] = mapped_column(String(64))
    register_year: Mapped[int] = mapped_column(Integer)
    register_rank: Mapped[int] = mapped_column(Integer)
    grade: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(200))
    conferred_on: Mapped[date] = mapped_column(Date)
    credits_earned: Mapped[float] = mapped_column(Float)
    credits_required: Mapped[float] = mapped_column(Float)
    average: Mapped[float | None] = mapped_column(Float, nullable=True)
    honour: Mapped[str | None] = mapped_column(String(80), nullable=True)
    evidence_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16))
    conferred_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    withdrawn_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    withdrawal_reason: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    cycle: Mapped[int] = mapped_column(Integer, default=1, server_default='1')


class DegreeRegisterRow(Base):
    """The next free line of each year: whoever confers holds it until the end of the transaction."""
    __tablename__ = 'degree_registers'
    institution_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    register_year: Mapped[int] = mapped_column(Integer, primary_key=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PriorCreditsRow(Base):
    """Every recognition is kept; the last one counts."""
    __tablename__ = 'recognised_prior_credits'
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(64), index=True)
    student_id: Mapped[str] = mapped_column(String(64), index=True)
    credits: Mapped[float] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(String(1000))
    recognised_by: Mapped[str] = mapped_column(String(64))
    recognised_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cycle: Mapped[int] = mapped_column(Integer, default=1, server_default='1')


def _award(row):
    values = {f.name: getattr(row, f.name) for f in fields(Award)}
    values |= {k: v.replace(tzinfo=UTC) for k, v in values.items() if isinstance(v, datetime) and not v.tzinfo}
    return Award(**{**values, 'state': AwardState(row.state), 'grade': Grade(row.grade)})


def _values(award):
    return {**asdict(award), 'state': award.state.value, 'grade': award.grade.value}


class SqlGraduationRepository:
    def __init__(self, sessions):
        self.sf = sessions

    def _awards(self, query):
        with self.sf() as s:
            return tuple(_award(r) for r in s.scalars(query).all())

    def awards(self, institution_id, *, ids=None, student_id=None):
        query = select(DegreeAwardRow).where(DegreeAwardRow.institution_id == institution_id)
        if ids is not None:
            query = query.where(DegreeAwardRow.id.in_(list(ids)))
        if student_id is not None:
            query = query.where(DegreeAwardRow.student_id == student_id)
        return self._awards(query.order_by(DegreeAwardRow.register_year.desc(), DegreeAwardRow.register_rank.desc()))

    def standing_award(self, institution_id, student_id):
        return next((a for a in self.awards(institution_id, student_id=student_id) if a.is_conferred), None)

    def award_for_update(self, institution_id, award_id):
        return next(iter(self._awards(select(DegreeAwardRow).where(
            DegreeAwardRow.id == award_id, DegreeAwardRow.institution_id == institution_id).with_for_update())), None)

    def last_titles(self, institution_id):
        """By programme."""
        return {a.program_unit_id: a.title for a in reversed(self.awards(institution_id)) if a.is_conferred}

    def next_rank(self, institution_id, year):
        """Two people conferring at once: the second waits here, then reads after the first."""
        where = (DegreeRegisterRow.institution_id == institution_id, DegreeRegisterRow.register_year == year)
        with self.sf() as s:
            if not s.scalar(select(DegreeRegisterRow).where(*where).with_for_update()):
                try:
                    with s.begin_nested():
                        s.add(DegreeRegisterRow(institution_id=institution_id, register_year=year, opened_at=datetime.now(UTC)))
                except IntegrityError:
                    s.scalar(select(DegreeRegisterRow).where(*where).with_for_update())
            last = s.scalar(select(DegreeAwardRow.register_rank).where(
                DegreeAwardRow.institution_id == institution_id, DegreeAwardRow.register_year == year).order_by(
                DegreeAwardRow.register_rank.desc()).limit(1))
            s.commit()
            return (last or 0) + 1

    def _add(self, rows):
        with self.sf() as s:
            s.add_all(rows)
            s.commit()

    def add(self, awards):
        self._add([DegreeAwardRow(**_values(a)) for a in awards])

    def update(self, award):
        with self.sf() as s:
            s.execute(update(DegreeAwardRow).where(DegreeAwardRow.id == award.id).values(**_values(award)))
            s.commit()

    def recognise(self, recognition: PriorCredits):
        self._add([PriorCreditsRow(**asdict(recognition))])

    def recognised_credits(self, institution_id, cycles):
        """`cycles` is {student: cycle}; only what was recognised in that cycle counts."""
        with self.sf() as s:
            rows = s.execute(select(PriorCreditsRow.student_id, PriorCreditsRow.cycle, PriorCreditsRow.credits).where(
                PriorCreditsRow.institution_id == institution_id, PriorCreditsRow.student_id.in_(list(cycles))).order_by(
                PriorCreditsRow.recognised_at, PriorCreditsRow.id)).all()
        return {student_id: credits for student_id, cycle, credits in rows if cycle == cycles[student_id]}
