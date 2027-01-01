"""Read side of identity: never writes."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from uuid import uuid4
import hashlib
import secrets
import hmac

from app.modules.identity.application.ports import AccountRepository, PasswordHasher, SessionRepository, TokenIssuer, RecoveryChallengeRepository, VerificationSender
from app.modules.identity.domain.model import Account, AccountState, AuthTokens, RefreshSession, SessionView, RecoveryChallenge
from app.modules.identity.application.inputs import RegisterInput


class IdentityQueries:
    def __init__(self, *, accounts: AccountRepository, sessions: SessionRepository, hasher: PasswordHasher, tokens: TokenIssuer, now: callable, recovery=None, verification_sender=None) -> None:
        self.accounts = accounts
        self.sessions = sessions
        self.hasher = hasher
        self.tokens = tokens
        self.now = now
        self.recovery = recovery
        self.verification_sender = verification_sender
    def list_sessions(self, account_id: str) -> list[SessionView]:
        now = self.now()
        return [
            SessionView(id=s.id, device_name=s.device_name, created_at=s.created_at, expires_at=s.expires_at, active=s.is_active(now))
            for s in self.sessions.list_for_account(account_id)
        ]
