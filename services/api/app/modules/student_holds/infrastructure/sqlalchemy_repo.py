import json

from sqlalchemy import Date, DateTime, Integer, String, Text, select, update
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.student_holds.domain.model import HoldPolicy, PlacedHold, Process, Reason, Waiver
from app.shared.infrastructure.database import Base


class StudentHoldRulesRow(Base):
    __tablename__ = 'student_hold_rules'
    institution_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    blocked_json: Mapped[str] = mapped_column(Text)
    row_version: Mapped[int] = mapped_column(Integer)
    updated_by: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[object] = mapped_column(DateTime(timezone=True))


class StudentHoldRow(Base):
    __tablename__ = 'student_holds'
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(64))
    student_id: Mapped[str] = mapped_column(String(64), index=True)
    reason: Mapped[str] = mapped_column(String(300))
    processes_json: Mapped[str] = mapped_column(Text)
    placed_by: Mapped[str] = mapped_column(String(64))
    placed_at: Mapped[object] = mapped_column(DateTime(timezone=True))
    expires_on: Mapped[object | None] = mapped_column(Date, nullable=True)
    released_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    released_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)
    release_note: Mapped[str | None] = mapped_column(String(300), nullable=True)


class StudentHoldWaiverRow(Base):
    __tablename__ = 'student_hold_waivers'
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(64))
    student_id: Mapped[str] = mapped_column(String(64), index=True)
    processes_json: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(String(300))
    until_date: Mapped[object] = mapped_column(Date)
    granted_by: Mapped[str] = mapped_column(String(64))
    granted_at: Mapped[object] = mapped_column(DateTime(timezone=True))


def _set(raw):
    return frozenset(Process(code) for code in json.loads(raw))


class SqlStudentHoldRepository:
    def __init__(self, sessions):
        self.sessions = sessions

    def policy(self, institution_id):
        with self.sessions() as s:
            r = s.get(StudentHoldRulesRow, institution_id)
            if not r:
                return None
            pairs = frozenset((Reason(reason), Process(process)) for reason, process in json.loads(r.blocked_json))
            return HoldPolicy(r.institution_id, pairs, r.row_version, r.updated_by, r.updated_at)

    def save_policy(self, policy):
        values = {'blocked_json': json.dumps(sorted(policy.blocked)), 'row_version': policy.row_version,
                  'updated_by': policy.updated_by, 'updated_at': policy.updated_at}
        with self.sessions() as s:
            if policy.row_version == 1:
                s.add(StudentHoldRulesRow(institution_id=policy.institution_id, **values))
            elif s.execute(update(StudentHoldRulesRow).where(
                    StudentHoldRulesRow.institution_id == policy.institution_id,
                    StudentHoldRulesRow.row_version == policy.row_version - 1).values(**values)).rowcount != 1:
                s.rollback()
                raise ValueError('hold_rules_concurrent_modification')
            s.commit()

    def placed(self, institution_id, student_id):
        with self.sessions() as s:
            return tuple(PlacedHold(r.id, r.institution_id, r.student_id, r.reason, _set(r.processes_json), r.placed_by,
                                    r.placed_at, r.expires_on, r.released_by, r.released_at, r.release_note)
                         for r in s.scalars(select(StudentHoldRow).where(
                             StudentHoldRow.institution_id == institution_id, StudentHoldRow.student_id == student_id)
                             .order_by(StudentHoldRow.placed_at.desc(), StudentHoldRow.id)))

    def add_placed(self, h):
        with self.sessions() as s:
            s.add(StudentHoldRow(id=h.id, institution_id=h.institution_id, student_id=h.student_id, reason=h.reason,
                                 processes_json=json.dumps(sorted(h.processes)), placed_by=h.placed_by,
                                 placed_at=h.placed_at, expires_on=h.expires_on))
            s.commit()

    def save_release(self, h):
        with self.sessions() as s:
            if s.execute(update(StudentHoldRow).where(
                    StudentHoldRow.id == h.id, StudentHoldRow.released_at.is_(None)).values(
                    released_by=h.released_by, released_at=h.released_at, release_note=h.release_note)).rowcount != 1:
                s.rollback()
                raise ValueError('student_hold_concurrent_modification')
            s.commit()

    def waivers(self, institution_id, student_id):
        with self.sessions() as s:
            return tuple(Waiver(r.id, r.institution_id, r.student_id, _set(r.processes_json), r.reason, r.until_date,
                                r.granted_by, r.granted_at)
                         for r in s.scalars(select(StudentHoldWaiverRow).where(
                             StudentHoldWaiverRow.institution_id == institution_id,
                             StudentHoldWaiverRow.student_id == student_id)
                             .order_by(StudentHoldWaiverRow.granted_at.desc(), StudentHoldWaiverRow.id)))

    def add_waiver(self, w):
        with self.sessions() as s:
            s.add(StudentHoldWaiverRow(id=w.id, institution_id=w.institution_id, student_id=w.student_id,
                                       processes_json=json.dumps(sorted(w.processes)), reason=w.reason,
                                       until_date=w.until, granted_by=w.granted_by, granted_at=w.granted_at))
            s.commit()
