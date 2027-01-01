from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime

from sqlalchemy import DateTime, String, select
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.identity.domain.claims import AccountClaim
from app.shared.infrastructure.database import Base


class AccountClaimRow(Base):
    __tablename__ = 'account_claims'
    account_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    opened_by: Mapped[str] = mapped_column(String(240))
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def _utc(moment):
    return moment.replace(tzinfo=UTC) if moment and not moment.tzinfo else moment


def _claim(r):
    return r and AccountClaim(r.account_id, r.opened_by, r.code_hash, _utc(r.expires_at), _utc(r.used_at),
                              _utc(r.created_at))


class SqlClaimReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def by_code(self, code_hash):
        with self.sessions() as s:
            return _claim(s.scalar(select(AccountClaimRow).where(AccountClaimRow.code_hash == code_hash)))


class SqlClaimStore(SqlClaimReads):
    def by_code_for_update(self, code_hash):
        """Two phones using the same code: the second waits, then reads that it has been used."""
        with self.sessions() as s:
            return _claim(s.scalar(select(AccountClaimRow).where(AccountClaimRow.code_hash == code_hash).with_for_update()))

    def save(self, claim):
        with self.sessions() as s:
            s.merge(AccountClaimRow(**asdict(claim)))
            s.commit()
