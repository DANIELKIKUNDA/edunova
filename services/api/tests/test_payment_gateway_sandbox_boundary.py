from __future__ import annotations

from unittest.mock import Mock

import pytest

from app.modules.payment_gateway.application.service import PaymentGatewayService
from app.shared.config.environment import payment_gateway_sandbox_secret


STRONG = "s" * 32


def test_production_never_enables_the_student_fee_sandbox():
    assert payment_gateway_sandbox_secret("production", "sandbox", STRONG) is None
    assert payment_gateway_sandbox_secret("production", "disabled", None) is None


def test_pilot_environments_need_explicit_opt_in_and_a_strong_secret():
    assert payment_gateway_sandbox_secret("preproduction", "disabled", STRONG) is None
    assert payment_gateway_sandbox_secret("staging", "sandbox", STRONG) == STRONG
    with pytest.raises(RuntimeError, match="PAYMENT_SANDBOX_SECRET"):
        payment_gateway_sandbox_secret("preproduction", "sandbox", None)
    with pytest.raises(RuntimeError, match="PAYMENT_SANDBOX_SECRET"):
        payment_gateway_sandbox_secret("staging", "sandbox", "edunova-sandbox-secret")


def test_development_and_test_keep_a_working_sandbox():
    assert payment_gateway_sandbox_secret("test", "disabled", None)
    assert payment_gateway_sandbox_secret("development", "disabled", "custom") == "custom"


def _service_without_sandbox():
    return PaymentGatewayService(Mock(), Mock(), Mock(), Mock(), Mock(), Mock(), secrets={})


def test_unconfigured_sandbox_rejects_forged_callbacks_with_the_public_default_key():
    from hmac import new as hmac_new
    from json import dumps

    service = _service_without_sandbox()
    payload = {"status": "succeeded"}
    envelope = {"event_id": "e1", "intent_id": "i1", "status": "succeeded", "provider_reference": "r1", "payload": payload}
    forged = hmac_new(b"edunova-sandbox-secret", dumps(envelope, sort_keys=True, separators=(",", ":")).encode(), "sha256").hexdigest()
    with pytest.raises(PermissionError, match="payment_provider_not_configured"):
        service.callback("sandbox", "e1", "i1", "succeeded", "r1", payload, forged)
    with pytest.raises(PermissionError, match="payment_provider_not_configured"):
        service.sign_sandbox(b"{}")


def test_unconfigured_sandbox_rejects_new_intents():
    student = Mock(institution_id="inst-1", account_id="acct-1")
    repo = Mock()
    repo.by_idempotency.return_value = None
    student_repo = Mock()
    student_repo.get.return_value = student
    service = PaymentGatewayService(repo, Mock(), Mock(), student_repo, Mock(), Mock(), secrets={})
    with pytest.raises(PermissionError, match="payment_provider_not_configured"):
        service.initiate("acct-1", "inst-1", "student-1", 1000, "CDF", "sandbox", "+243990000000", "key-1")
    repo.save.assert_not_called()
