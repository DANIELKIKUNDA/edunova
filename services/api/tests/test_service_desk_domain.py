from datetime import UTC, datetime

import pytest

from app.modules.service_desk.domain.model import RequestState, ServiceRequest

NOW = datetime(2026, 1, 5, 12, tzinfo=UTC)


def request():
    return ServiceRequest.submit("r", "i", "s", "a", "transcript", "Subject", "", lambda: NOW)


def test_request_follows_its_workflow():
    with pytest.raises(ValueError, match="service_request_invalid_transition"):
        request().ensure_can_move_to(RequestState.FULFILLED)
    with pytest.raises(ValueError, match="service_request_reason_required"):
        request().moved_to(RequestState.REJECTED, " ", NOW)


def test_only_approved_requests_are_fulfilled():
    with pytest.raises(ValueError, match="service_request_not_approved"):
        request().fulfilled("doc", "0" * 64, 1, NOW)


def test_faculty_admins_work_the_desk():
    from app.modules.access_control.application.contracts import Permission, default_rights
    assert default_rights('faculty_admin').allows(Permission.REQUESTS_HANDLE)
    assert not default_rights('teacher').allows(Permission.REQUESTS_HANDLE)


def test_cancellation_belongs_to_the_requester():
    from app.modules.service_desk.domain.policies import only_requester_may_apply
    assert only_requester_may_apply(RequestState.CANCELLED)
    assert not only_requester_may_apply(RequestState.APPROVED)
