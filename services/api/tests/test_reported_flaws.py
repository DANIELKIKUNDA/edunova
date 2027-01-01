"""Flaws reported during the architecture work, each one closed with its proof."""
from datetime import UTC, datetime

import pytest

from app.modules.campus_operations.domain.model import AttendancePolicy, AttendanceReview, ProximityMode
from app.modules.trust_governance.domain.model import MfaCredential, ensure_enrollment_can_start

NOW = datetime(2026, 12, 24, tzinfo=UTC)


def configure(**location):
    values = dict(qr_ttl_seconds=30, require_device_binding=False, require_location=True,
                  location_latitude=-11.66, location_longitude=27.48, radius_meters=100,
                  max_accuracy_meters=50, require_network_proof=False,
                  proximity_mode=list(ProximityMode)[0],
                  proximity_ttl_seconds=10, now=NOW)
    values.update(location)
    return AttendancePolicy.configure(None, 'p', 'i', **values)


@pytest.mark.parametrize('latitude,longitude,accuracy', [
    (float('nan'), 27.48, 5.0), (-11.66, float('nan'), 5.0), (-11.66, 27.48, float('nan')),
    (float('inf'), 27.48, 5.0), (-11.66, 27.48, -1.0), (200.0, 27.48, 5.0),
])
def test_impossible_location_is_sent_to_review(latitude, longitude, accuracy):
    found = configure().assess_scan(device_id='d' * 8, bound_device=lambda: None, proximity_verified=lambda: True,
                                    latitude=latitude, longitude=longitude, accuracy_m=accuracy)
    assert found.review == AttendanceReview.NEEDS_REVIEW
    assert 'location_invalid' in found.evidence


def test_policy_refuses_impossible_campus_coordinates():
    with pytest.raises(ValueError, match='attendance_policy_invalid'):
        configure(location_latitude=float('nan'))


def test_enabled_mfa_cannot_be_replaced():
    with pytest.raises(ValueError, match='mfa_already_enabled'):
        ensure_enrollment_can_start(MfaCredential('a', 'x', True, NOW, NOW))
    ensure_enrollment_can_start(MfaCredential('a', 'x', False, NOW))
    ensure_enrollment_can_start(None)


def test_ledger_verification_is_reserved_to_platform_security():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.modules.identity.api.router import current_auth
    from app.modules.identity.application.auth_context import AuthContext
    fields = {name: 'ordinary-account' for name in AuthContext.__dataclass_fields__}
    app.dependency_overrides[current_auth] = lambda: AuthContext(**fields)
    try:
        response = TestClient(app).get('/v1/trust/security-ledger/verify')
        assert response.status_code == 403
    finally:
        app.dependency_overrides.pop(current_auth, None)
