"""Answers already given to a write, keyed by (account, Idempotency-Key).

The row is written in the same transaction as the business data: either both
exist or neither does.
"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, Integer, LargeBinary, String, select
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.infrastructure.database import Base


class RequestIdempotencyRow(Base):
    __tablename__ = "request_idempotency"
    account_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    status_code: Mapped[int] = mapped_column(Integer)
    content_type: Mapped[str] = mapped_column(String(120))
    response_body: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class IdempotencyStore:
    """Use inside a unit of work only."""

    def __init__(self, sessions):
        self.sessions = sessions

    def find(self, account_id: str, key: str) -> RequestIdempotencyRow | None:
        with self.sessions() as s:
            return s.scalar(select(RequestIdempotencyRow).where(
                RequestIdempotencyRow.account_id == account_id,
                RequestIdempotencyRow.idempotency_key == key))

    def claim(self, account_id: str, key: str, request_hash: str) -> None:
        """Raises IntegrityError when another request holds the same key."""
        with self.sessions() as s:
            s.add(RequestIdempotencyRow(
                account_id=account_id, idempotency_key=key, request_hash=request_hash,
                status_code=0, content_type="", response_body=b"", created_at=datetime.now(UTC)))
            s.commit()

    def complete(self, account_id: str, key: str, status_code: int, content_type: str, body: bytes) -> None:
        with self.sessions() as s:
            row = s.get(RequestIdempotencyRow, (account_id, key))
            row.status_code, row.content_type, row.response_body = status_code, content_type, body
            s.commit()
