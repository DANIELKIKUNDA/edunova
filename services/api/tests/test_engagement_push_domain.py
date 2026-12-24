import pytest

from app.modules.engagement.domain.policies import ensure_push_registration


def test_push_registration_rules():
    with pytest.raises(ValueError, match="unsupported_push_platform"):
        ensure_push_registration("fax", "x" * 20)
    with pytest.raises(ValueError, match="invalid_push_token"):
        ensure_push_registration("ios", "short")
