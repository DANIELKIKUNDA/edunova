from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum


NO_PASSWORD = "!"


class AccountState(StrEnum):
    ACTIVE = "active"
    LOCKED = "locked"
    DISABLED = "disabled"
    UNCLAIMED = "unclaimed"  # opened by an institution; its owner has not chosen a password yet


@dataclass
class Account:
    id: str
    display_name: str
    password_hash: str
    created_at: datetime
    email: str | None = None
    phone_number: str | None = None
    state: AccountState = AccountState.ACTIVE
    token_version: int = 1

    def __post_init__(self) -> None:
        if self.state != AccountState.UNCLAIMED and not self.email and not self.phone_number:
            raise ValueError("email_or_phone_required")
        if self.email:
            self.email = self.email.strip().lower()
        if self.phone_number:
            self.phone_number = self.phone_number.strip()

    @staticmethod
    def opened_for(account_id: str, display_name: str, now: datetime) -> Account:
        """Nobody can sign in to it: it has no login, and no password matches."""
        return Account(account_id, display_name.strip()[:160], NO_PASSWORD, now, state=AccountState.UNCLAIMED)

    def claimed_with(self, login: str, password_hash: str) -> Account:
        if self.state != AccountState.UNCLAIMED:
            raise ValueError("account_claim_closed")
        login = login.strip()
        by_email = "@" in login
        return replace(self, email=login if by_email else None, phone_number=None if by_email else login,
                       password_hash=password_hash, state=AccountState.ACTIVE)

    def ensure_active(self) -> None:
        if self.state != AccountState.ACTIVE:
            raise ValueError("account_not_active")

    def ensure_token_is_current(self, token_version: int) -> None:
        if token_version != self.token_version:
            raise ValueError("token_revoked")

    def invalidate_access_tokens(self) -> None:
        self.token_version += 1

    def replace_password(self, password_hash: str) -> None:
        """A new password always invalidates the access tokens already issued."""
        self.password_hash = password_hash
        self.invalidate_access_tokens()


@dataclass
class RefreshSession:
    id: str
    account_id: str
    token_hash: str
    created_at: datetime
    expires_at: datetime | None
    device_name: str | None = None
    revoked_at: datetime | None = None
    replaced_by: str | None = None

    def is_active(self, now: datetime) -> bool:
        return self.revoked_at is None and (self.expires_at is None or now < self.expires_at)

    def was_rotated(self) -> bool:
        return self.revoked_at is not None and bool(self.replaced_by)

    def can_be_revoked_by(self, account_id: str) -> bool:
        """An account revokes only its own sessions, and only once."""
        return self.account_id == account_id and self.revoked_at is None

    def revoke(self, now: datetime) -> None:
        self.revoked_at = now

    def replaced_with(self, session_id: str | None) -> None:
        self.replaced_by = session_id


@dataclass(frozen=True)
class AuthTokens:
    access_token: str
    refresh_token: str
    expires_in_seconds: int


@dataclass(frozen=True)
class SessionView:
    id: str
    device_name: str | None
    created_at: datetime
    expires_at: datetime | None
    active: bool


@dataclass(frozen=True)
class PasswordChangeResult:
    revoked_sessions: int


@dataclass
class RecoveryChallenge:
    id: str
    account_id: str
    destination: str
    channel: str
    code_hash: str
    created_at: datetime
    expires_at: datetime
    attempts_left: int = 5
    consumed_at: datetime | None = None

    def is_active(self, now: datetime) -> bool:
        return self.consumed_at is None and self.attempts_left > 0 and now < self.expires_at

    def verify_code(self, code: str) -> None:
        """A wrong code consumes one attempt; the caller persists the challenge."""
        supplied = hashlib.sha256(f"{self.id}:{code.strip()}".encode()).hexdigest()
        if not hmac.compare_digest(self.code_hash, supplied):
            self.attempts_left -= 1
            raise ValueError("invalid_recovery_code")

    def consume(self, now: datetime) -> None:
        self.consumed_at = now
