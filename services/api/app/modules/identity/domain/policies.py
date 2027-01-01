"""Identity rules that involve more than one object."""
import re
from datetime import datetime

from app.modules.identity.domain.model import Account, AccountState, RecoveryChallenge, RefreshSession

MIN_PASSWORD_LENGTH = 8


def ensure_access_token_claims(claims: dict) -> None:
    if claims.get("typ") != "access":
        raise ValueError("invalid_access_token")


def ensure_account_usable(account: Account | None) -> None:
    """An unknown account is reported exactly like a locked or disabled one."""
    if not account:
        raise ValueError("account_not_active")
    account.ensure_active()


def ensure_display_name_is_long_enough(display_name: str) -> None:
    if len(display_name.strip()) < 1:
        raise ValueError("display_name_too_short")


def ensure_password_is_long_enough(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError("password_too_short")


def ensure_login_is_free(existing: Account | None) -> None:
    if existing:
        raise ValueError("login_already_exists")


def ensure_credentials_are_valid(verified: bool) -> None:
    """Unknown login and wrong password are indistinguishable."""
    if not verified:
        raise ValueError("invalid_credentials")


def ensure_session_can_rotate(session: RefreshSession | None, now: datetime) -> None:
    if not session or not session.is_active(now):
        raise ValueError("invalid_refresh_token")


def ensure_current_password_is_correct(verified: bool) -> None:
    if not verified:
        raise ValueError("invalid_current_password")


def ensure_new_password_differs(matches_current: bool) -> None:
    if matches_current:
        raise ValueError("new_password_must_differ")


def ensure_challenge_usable(challenge: RecoveryChallenge | None, now: datetime) -> None:
    if not challenge or not challenge.is_active(now):
        raise ValueError("invalid_or_expired_recovery_challenge")


def waits_for_owner(account: Account | None) -> bool:
    return bool(account) and account.state == AccountState.UNCLAIMED


def ensure_login_looks_right(login: str) -> None:
    """An e-mail, or a phone number: nothing else can receive a recovery code."""
    text = login.strip()
    if "@" in text:
        right = len(text) <= 254 and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text)
    else:
        right = len(text) <= 32 and re.fullmatch(r"\+?\d{8,15}", re.sub(r"[\s().\-]", "", text))
    if not right:
        raise ValueError("login_invalid")
