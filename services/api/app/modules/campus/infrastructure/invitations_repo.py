from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime

from sqlalchemy import DateTime, Index, Integer, String, select, text, update
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.campus.domain.invitations import Invitation, InvitationState
from app.modules.campus.domain.model import CampusRole
from app.shared.infrastructure.database import Base


class InvitationRow(Base):
    __tablename__ = 'campus_invitations'
    __table_args__ = (Index('uq_campus_invitation_pending', 'institution_id', 'contact', unique=True,
                            sqlite_where=text("state='pending'"), postgresql_where=text("state='pending'")),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(64))
    contact: Mapped[str] = mapped_column(String(254))
    role: Mapped[str] = mapped_column(String(32))
    unit_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    state: Mapped[str] = mapped_column(String(16))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    invited_by: Mapped[str] = mapped_column(String(64))
    accepted_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def _utc(moment):
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _invitation(r):
    return r and Invitation(
        r.id, r.institution_id, r.contact, CampusRole(r.role), r.unit_id, r.code_hash, InvitationState(r.state),
        _utc(r.expires_at), r.invited_by, r.accepted_by, r.row_version, _utc(r.created_at), _utc(r.updated_at))


class SqlInvitationReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def _one(self, *where):
        with self.sessions() as s:
            return _invitation(s.scalar(select(InvitationRow).where(*where)))

    def pending(self, institution_id):
        with self.sessions() as s:
            return tuple(_invitation(r) for r in s.scalars(select(InvitationRow).where(
                InvitationRow.institution_id == institution_id, InvitationRow.state == InvitationState.PENDING)
                .order_by(InvitationRow.updated_at.desc(), InvitationRow.contact)))

    def by_code(self, code_hash):
        return self._one(InvitationRow.code_hash == code_hash)


class SqlInvitationStore(SqlInvitationReads):
    def get(self, institution_id, invitation_id):
        return self._one(InvitationRow.institution_id == institution_id, InvitationRow.id == invitation_id)

    def pending_for(self, institution_id, contact):
        return self._one(InvitationRow.institution_id == institution_id, InvitationRow.contact == contact,
                         InvitationRow.state == InvitationState.PENDING)

    def save(self, invitation, expected_version=None):
        values = {**asdict(invitation), 'role': invitation.role.value, 'state': invitation.state.value}
        with self.sessions() as s:
            if expected_version is None:
                s.add(InvitationRow(**values))
            elif s.execute(update(InvitationRow).where(
                    InvitationRow.id == invitation.id, InvitationRow.row_version == expected_version)
                    .values(**values)).rowcount != 1:
                raise ValueError('campus_concurrent_modification')
            s.commit()
