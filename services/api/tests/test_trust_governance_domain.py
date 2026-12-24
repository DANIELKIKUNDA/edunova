"""Pure tests of the trust governance rules."""
import pytest

from app.modules.trust_governance.domain.model import RetentionPolicy, ensure_enrollment_proven


def test_retention_stays_within_ten_years():
    RetentionPolicy.ensure_duration_in_range(3650)
    with pytest.raises(ValueError, match="retention_days_out_of_range"):
        RetentionPolicy.ensure_duration_in_range(3651)


def test_mfa_is_not_enabled_without_a_verified_code():
    with pytest.raises(ValueError, match="invalid_mfa_code"):
        ensure_enrollment_proven(object(), False)


# --- business values held by the domain
from app.modules.trust_governance.domain.model import RETENTION_GOVERNOR_ROLES, is_personal_only

def test_personal_space_and_retention_governors():
    assert is_personal_only('personal_note') and not is_personal_only('grade')
    assert RETENTION_GOVERNOR_ROLES == {'owner', 'rector', 'admin'}
