"""Inputs of the identity use cases."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from uuid import uuid4
import hashlib
import secrets
import hmac

from app.modules.identity.application.ports import AccountRepository, PasswordHasher, SessionRepository, TokenIssuer, RecoveryChallengeRepository, VerificationSender
from app.modules.identity.domain.model import Account, AccountState, AuthTokens, RefreshSession, SessionView, RecoveryChallenge



@dataclass(frozen=True)
class RegisterInput:
    display_name: str
    password: str
    email: str | None = None
    phone_number: str | None = None
    device_name: str | None = None
