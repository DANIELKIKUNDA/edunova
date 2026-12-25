"""Pure domain rules of identity."""
import hashlib
from datetime import UTC, datetime, timedelta

import pytest

from app.modules.identity.domain.model import RecoveryChallenge
from app.modules.identity.domain.policies import ensure_password_is_long_enough

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def test_password_has_a_minimum_length():
    with pytest.raises(ValueError, match='password_too_short'):
        ensure_password_is_long_enough('1234567')


def test_a_wrong_recovery_code_consumes_an_attempt():
    challenge = RecoveryChallenge('c', 'a', 'd', 'email', hashlib.sha256(b'c:123456').hexdigest(),
                                  NOW, NOW + timedelta(minutes=10))
    with pytest.raises(ValueError, match='invalid_recovery_code'):
        challenge.verify_code('000000')
    assert challenge.attempts_left == 4
    challenge.verify_code(' 123456 ')


def test_a_session_is_revoked_only_once_and_only_by_its_account():
    from datetime import UTC, datetime
    from app.modules.identity.domain.model import RefreshSession
    now = datetime(2026, 1, 1, tzinfo=UTC)
    session = RefreshSession('s', 'a', 'h', now, None)
    assert session.can_be_revoked_by('a') and not session.can_be_revoked_by('b')
    session.revoke(now)
    assert not session.can_be_revoked_by('a')
