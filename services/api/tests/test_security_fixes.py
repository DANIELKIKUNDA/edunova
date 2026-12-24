"""Regressions for three defects found while reorganising the architecture."""
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.modules.campus.application.contracts import MemberRole
from app.modules.campus_operations.domain.model import AnnouncementState
from split_services import campus_operations_service


def test_wrong_recovery_codes_are_counted_in_the_real_database(monkeypatch):
    """The failed attempt must be committed even though the request is refused."""
    from app.modules.identity.application.inputs import RegisterInput
    from app.modules.identity.infrastructure.memory import InMemoryVerificationSender
    from app.runtime import runtime

    commands = runtime.identity_commands
    sender = InMemoryVerificationSender()
    monkeypatch.setattr(commands, 'verification_sender', sender)
    commands.register(RegisterInput(display_name='R', password='StrongPass123', email='attempts@example.com'))
    challenge = commands.request_password_recovery('attempts@example.com')
    good = sender.sent[-1]['code']
    wrong = '000000' if good != '000000' else '111111'
    for _ in range(5):
        with pytest.raises(ValueError, match='invalid_recovery_code'):
            commands.confirm_password_recovery(challenge_id=challenge, code=wrong, new_password='RecoveredPass456')
    assert commands.recovery.get(challenge).attempts_left == 0
    with pytest.raises(ValueError, match='invalid_or_expired_recovery_challenge'):
        commands.confirm_password_recovery(challenge_id=challenge, code=good, new_password='RecoveredPass456')


def operations(role, **overrides):
    repo, campus, teaching = Mock(), Mock(), Mock()
    campus.active_member.return_value = SimpleNamespace(role=role)
    service = campus_operations_service(repo, campus, teaching, lambda: datetime.now(UTC), **overrides)
    return service, repo, campus, teaching


def test_a_student_can_justify_an_absence_when_eligibility_is_checked():
    delivery = SimpleNamespace(assert_student_eligible=Mock())
    service, repo, campus, teaching = operations(MemberRole.STUDENT, delivery=delivery)
    repo.attendance_session.return_value = SimpleNamespace(offering_id='o1')
    teaching.offering.return_value = SimpleNamespace(cohort_id='c1')
    campus.cohort_student_ids.return_value = ['s1']
    repo.absence_for_student_session.return_value = None
    request = service.submit_absence('s1', 'i1', 'sess', 'Malade, certificat joint')
    assert request.student_account_id == 's1'
    delivery.assert_student_eligible.assert_called_once_with('s1', 'i1', 'o1')


@pytest.mark.parametrize('role', [MemberRole.STUDENT, MemberRole.TEACHER])
def test_only_the_administration_retracts_an_institution_wide_announcement(role):
    service, repo, _, _ = operations(role)
    repo.announcement.return_value = SimpleNamespace(offering_id=None, row_version=1, state=AnnouncementState.PUBLISHED)
    with pytest.raises((PermissionError, ValueError)) as error:
        service.retract_announcement('a', 'i1', 'n1', 'erreur', 1)
    assert isinstance(error.value, PermissionError), error.value
    repo.save_announcement.assert_not_called()
