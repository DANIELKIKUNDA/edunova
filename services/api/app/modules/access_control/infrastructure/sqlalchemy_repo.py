import json

from sqlalchemy import Boolean, DateTime, Integer, String, Text, delete, select, update
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.access_control.domain.catalog import Permission
from app.modules.access_control.domain.model import Assignment, Profile
from app.shared.infrastructure.database import Base


class AccessProfileRow(Base):
    __tablename__ = 'access_profiles'
    institution_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(80))
    permissions_json: Mapped[str] = mapped_column(Text)
    custom: Mapped[bool] = mapped_column(Boolean)
    row_version: Mapped[int] = mapped_column(Integer)
    updated_by: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[object] = mapped_column(DateTime(timezone=True))


class AccessAssignmentRow(Base):
    __tablename__ = 'access_assignments'
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(64), index=True)
    account_id: Mapped[str] = mapped_column(String(64), index=True)
    profile_key: Mapped[str] = mapped_column(String(64))
    unit_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    assigned_by: Mapped[str] = mapped_column(String(64))
    assigned_at: Mapped[object] = mapped_column(DateTime(timezone=True))


_KNOWN = frozenset(Permission)


def _profile(r):
    # A permission retired from the catalogue simply stops counting.
    codes = frozenset(Permission(c) for c in json.loads(r.permissions_json) if c in _KNOWN)
    return Profile(r.institution_id, r.key, r.title, codes, r.custom, r.row_version, r.updated_by, r.updated_at)


def _assignment(r):
    return Assignment(r.id, r.institution_id, r.account_id, r.profile_key, r.unit_id, r.assigned_by, r.assigned_at)


class SqlAccessRepository:
    def __init__(self, sessions):
        self.sessions = sessions

    def profile(self, institution_id, key):
        with self.sessions() as s:
            row = s.get(AccessProfileRow, (institution_id, key))
            return _profile(row) if row else None

    def profiles(self, institution_id):
        with self.sessions() as s:
            return tuple(_profile(r) for r in s.scalars(select(AccessProfileRow).where(
                AccessProfileRow.institution_id == institution_id).order_by(AccessProfileRow.title, AccessProfileRow.key)))

    def save_profile(self, p):
        values = {'title': p.title, 'permissions_json': json.dumps(sorted(p.permissions)), 'custom': p.custom,
                  'row_version': p.row_version, 'updated_by': p.updated_by, 'updated_at': p.updated_at}
        with self.sessions() as s:
            if p.row_version == 1:
                s.add(AccessProfileRow(institution_id=p.institution_id, key=p.key, **values))
            elif s.execute(update(AccessProfileRow).where(
                    AccessProfileRow.institution_id == p.institution_id, AccessProfileRow.key == p.key,
                    AccessProfileRow.row_version == p.row_version - 1).values(**values)).rowcount != 1:
                s.rollback()
                raise ValueError('access_concurrent_modification')
            s.commit()

    def assignment(self, institution_id, assignment_id):
        with self.sessions() as s:
            row = s.scalar(select(AccessAssignmentRow).where(
                AccessAssignmentRow.institution_id == institution_id, AccessAssignmentRow.id == assignment_id))
            return _assignment(row) if row else None

    def assignments(self, institution_id, account_id=None):
        query = select(AccessAssignmentRow).where(AccessAssignmentRow.institution_id == institution_id)
        if account_id:
            query = query.where(AccessAssignmentRow.account_id == account_id)
        with self.sessions() as s:
            return tuple(_assignment(r) for r in s.scalars(
                query.order_by(AccessAssignmentRow.assigned_at, AccessAssignmentRow.id)))

    def add_assignment(self, a):
        with self.sessions() as s:
            s.add(AccessAssignmentRow(id=a.id, institution_id=a.institution_id, account_id=a.account_id,
                                      profile_key=a.profile_key, unit_id=a.unit_id, assigned_by=a.assigned_by,
                                      assigned_at=a.assigned_at))
            s.commit()

    def remove_assignment(self, a):
        with self.sessions() as s:
            s.execute(delete(AccessAssignmentRow).where(AccessAssignmentRow.id == a.id))
            s.commit()
