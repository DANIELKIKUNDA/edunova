"""Write side of identity: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional

from dataclasses import dataclass
from datetime import timedelta
from uuid import uuid4
import hashlib
import secrets

from app.modules.identity.application.ports import AccountRepository, PasswordHasher, SessionRepository, TokenIssuer, RecoveryChallengeRepository, VerificationSender
from app.modules.identity.domain.model import Account, AuthTokens, RefreshSession, RecoveryChallenge
from app.modules.identity.domain.policies import (ensure_account_usable, ensure_challenge_usable, ensure_credentials_are_valid,
    ensure_current_password_is_correct, ensure_display_name_is_long_enough, ensure_login_is_free,
    ensure_new_password_differs, ensure_password_is_long_enough, ensure_session_can_rotate)
from app.modules.identity.application.inputs import RegisterInput


class IdentityCommands:
    def __init__(self, queries, unit_of_work, *, accounts: AccountRepository, sessions: SessionRepository, hasher: PasswordHasher, tokens: TokenIssuer, now: callable, recovery=None, verification_sender=None) -> None:
        self.queries = queries
        self.unit_of_work = unit_of_work
        self.accounts = accounts
        self.sessions = sessions
        self.hasher = hasher
        self.tokens = tokens
        self.now = now
        self.recovery = recovery
        self.verification_sender = verification_sender
    @transactional
    def register(self, data: RegisterInput) -> tuple[Account, AuthTokens]:
        ensure_display_name_is_long_enough(data.display_name)
        ensure_password_is_long_enough(data.password)
        if data.email:
            ensure_login_is_free(self.accounts.find_by_login(data.email))
        if data.phone_number:
            ensure_login_is_free(self.accounts.find_by_login(data.phone_number))
        now = self.now()
        account = Account(
            id=str(uuid4()),
            display_name=data.display_name.strip(),
            email=data.email,
            phone_number=data.phone_number,
            password_hash=self.hasher.hash(data.password),
            created_at=now,
        )
        self.accounts.save(account)
        return account, self._create_session(account, data.device_name)
    @transactional
    def login(self, *, login: str, password: str, device_name: str | None = None) -> tuple[Account, AuthTokens]:
        account = self.accounts.find_by_login(login)
        ensure_credentials_are_valid(bool(account) and self.hasher.verify(account.password_hash, password))
        account.ensure_active()
        return account, self._create_session(account, device_name)
    def refresh(self, refresh_token: str, device_name: str | None = None) -> AuthTokens:
        token_hash = self.tokens.hash_refresh(refresh_token)
        old = self.sessions.get_by_hash(token_hash)
        now = self.now()
        if old and old.was_rotated():
            # Reuse of a rotated token is treated as credential theft: revoke every session
            # and invalidate access tokens by bumping token_version.
            account = self.accounts.get(old.account_id)
            if account:
                self.sessions.revoke_all(account.id, now)
                account.invalidate_access_tokens()
                self.accounts.save(account)
        ensure_session_can_rotate(old, now)
        account = self.accounts.get(old.account_id)
        ensure_account_usable(account)
        old.revoke(now)
        tokens = self._create_session(account, device_name or old.device_name)
        new_hash = self.tokens.hash_refresh(tokens.refresh_token)
        replacement = self.sessions.get_by_hash(new_hash)
        old.replaced_with(replacement.id if replacement else None)
        self.sessions.save(old)
        return tokens
    @transactional
    def logout(self, refresh_token: str) -> None:
        token_hash = self.tokens.hash_refresh(refresh_token)
        session = self.sessions.get_by_hash(token_hash)
        if session and session.revoked_at is None:
            session.revoke(self.now())
            self.sessions.save(session)
    @transactional
    def revoke_session(self, *, account_id: str, session_id: str) -> bool:
        return self.sessions.revoke(account_id, session_id, self.now())
    @transactional
    def logout_all(self, account_id: str) -> int:
        now = self.now()
        count = self.sessions.revoke_all(account_id, now)
        account = self.accounts.get(account_id)
        if account:
            account.invalidate_access_tokens()
            self.accounts.save(account)
        return count
    @transactional
    def change_password(self, *, account_id: str, current_password: str, new_password: str) -> None:
        account = self.accounts.get(account_id)
        ensure_account_usable(account)
        ensure_current_password_is_correct(self.hasher.verify(account.password_hash, current_password))
        ensure_password_is_long_enough(new_password)
        ensure_new_password_differs(self.hasher.verify(account.password_hash, new_password))
        account.replace_password(self.hasher.hash(new_password))
        self.accounts.save(account)
        self.sessions.revoke_all(account_id, self.now())
    def request_password_recovery(self, login: str) -> str:
        if self.recovery is None or self.verification_sender is None or not getattr(self.verification_sender, "enabled", False):
            raise ValueError("recovery_not_configured")
        account = self.accounts.find_by_login(login)
        # Never disclose whether the account exists. Unknown logins get an opaque fake id.
        if not account:
            return str(uuid4())
        destination = account.phone_number or account.email or ""
        channel = "sms" if account.phone_number else "email"
        now = self.now()
        code = f"{secrets.randbelow(1_000_000):06d}"
        challenge_id = str(uuid4())
        code_hash = hashlib.sha256(f"{challenge_id}:{code}".encode()).hexdigest()
        challenge = RecoveryChallenge(
            id=challenge_id, account_id=account.id, destination=destination, channel=channel,
            code_hash=code_hash, created_at=now, expires_at=now + timedelta(minutes=10), attempts_left=5,
        )
        self.recovery.save(challenge)
        self.verification_sender.send(destination=destination, channel=channel, code=code)
        return challenge_id
    def confirm_password_recovery(self, *, challenge_id: str, code: str, new_password: str) -> None:
        if self.recovery is None:
            raise ValueError("recovery_not_configured")
        refused: ValueError | None = None
        with self.unit_of_work.transaction():
            challenge = self.recovery.get(challenge_id)
            now = self.now()
            ensure_challenge_usable(challenge, now)
            try:
                challenge.verify_code(code)
            except ValueError as error:
                # Commit the consumed attempt first: raising here would roll it back.
                self.recovery.save(challenge)
                refused = error
            else:
                ensure_password_is_long_enough(new_password)
                account = self.accounts.get(challenge.account_id)
                ensure_account_usable(account)
                account.replace_password(self.hasher.hash(new_password))
                self.accounts.save(account)
                self.sessions.revoke_all(account.id, now)
                challenge.consume(now)
                self.recovery.save(challenge)
        if refused:
            raise refused
    def _create_session(self, account: Account, device_name: str | None) -> AuthTokens:
        now = self.now()
        access_token, expires_in = self.tokens.issue_access(account, now)
        refresh_token, token_hash = self.tokens.new_refresh_token()
        self.sessions.save(
            RefreshSession(
                id=str(uuid4()),
                account_id=account.id,
                token_hash=token_hash,
                created_at=now,
                # Trusted-device sessions are persistent by product contract.
                # They end only by explicit revocation/logout or a critical security event.
                expires_at=None,
                device_name=device_name,
            )
        )
        return AuthTokens(access_token=access_token, refresh_token=refresh_token, expires_in_seconds=expires_in)
