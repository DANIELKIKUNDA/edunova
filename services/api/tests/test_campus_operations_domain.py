from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as Obj

import pytest

from app.modules.campus_operations.domain.model import AttendanceSession, AttendanceSessionState
from app.modules.campus_operations.domain.model import AttendancePolicy, AttendanceReview, AttendanceStatus, ProximityMode

NOW = datetime(2026, 10, 8, 8, tzinfo=UTC)


def planned():
    teaching = Obj(starts_at=NOW, ends_at=NOW + timedelta(hours=2), offering_id='o')
    return AttendanceSession.plan('s', 'i', 't', teaching, opens_at=None, closes_at=None,
                                  created_by='a', now=NOW)


def test_roll_call_lasts_thirty_minutes_by_default():
    assert planned().closes_at == NOW + timedelta(minutes=30)


def test_attendance_opens_once_and_accepts_only_the_current_code():
    opened = planned().open(1, NOW)
    assert opened.state == AttendanceSessionState.OPEN
    assert opened.accepts_qr(1, lambda: NOW)
    assert not opened.accepts_qr(0, lambda: NOW)
    with pytest.raises(ValueError, match='attendance_invalid_transition'):
        opened.open(2, NOW)


def policy(**changes):
    values = dict(id='p', institution_id='i', qr_ttl_seconds=15, require_device_binding=False, require_location=False,
                  location_latitude=0.0, location_longitude=0.0, radius_meters=80, max_accuracy_meters=50,
                  require_network_proof=False, proximity_mode=ProximityMode.NONE, proximity_ttl_seconds=10,
                  row_version=1, updated_at=NOW)
    return AttendancePolicy(**{**values, **changes})


def assess(p, **changes):
    values = dict(device_id='device-1', bound_device=lambda: 'device-1', proximity_verified=lambda: True,
                  latitude=0.0, longitude=0.0, accuracy_m=5)
    return p.assess_scan(**{**values, **changes})


def test_proofs_the_policy_does_not_ask_for_are_never_looked_up():
    def never():
        raise AssertionError('not required')
    result = assess(policy(), bound_device=never, proximity_verified=never, latitude=None)
    assert (result.risk_score, result.evidence, result.review) == (0, (), AttendanceReview.CLEAR)


@pytest.mark.parametrize('changes, scan, score, evidence', [
    ({'require_device_binding': True}, {'bound_device': lambda: None}, 70, ('device_binding_failed',)),
    ({'require_device_binding': True}, {'device_id': 'other'}, 70, ('device_binding_failed',)),
    ({'require_network_proof': True}, {}, 20, ('legacy_network_proof_untrusted',)),
    ({'proximity_mode': ProximityMode.SIGNED_BEACON}, {'proximity_verified': lambda: False}, 80,
     ('signed_proximity_failed',)),
    ({'require_location': True}, {'accuracy_m': None}, 50, ('location_missing',)),
    ({'require_location': True}, {'accuracy_m': 51}, 25, ('location_accuracy_low',)),
    ({'require_location': True}, {'latitude': 0.001}, 70, ('outside_radius:111m',)),
])
def test_each_failed_proof_adds_its_risk(changes, scan, score, evidence):
    result = assess(policy(**changes), **scan)
    assert (result.risk_score, result.evidence) == (score, evidence)
    assert result.review == (AttendanceReview.NEEDS_REVIEW if score >= 40 else AttendanceReview.CLEAR)


def test_risk_is_capped_and_evidence_keeps_its_order():
    p = policy(require_device_binding=True, require_network_proof=True, require_location=True,
               proximity_mode=ProximityMode.SIGNED_BEACON)
    result = assess(p, device_id=None, proximity_verified=lambda: False, latitude=None)
    assert result.risk_score == 100
    assert result.evidence == ('device_binding_failed', 'legacy_network_proof_untrusted',
                               'signed_proximity_failed', 'location_missing')


def test_arrival_is_late_only_after_ten_minutes():
    session = planned()
    assert session.arrival_status(NOW + timedelta(minutes=10)) == AttendanceStatus.PRESENT
    assert session.arrival_status(NOW + timedelta(minutes=10, seconds=1)) == AttendanceStatus.LATE


def test_teachers_publish_but_do_not_administer():
    from app.modules.access_control.application.contracts import Permission as P, default_rights
    teacher = default_rights('teacher')
    assert teacher.allows_in_own_courses(P.COMMUNICATION_ANNOUNCE) and not teacher.allows(P.COMMUNICATION_ANNOUNCE)
    faculty = default_rights('faculty_admin')
    assert faculty.allows(P.OPERATIONS_DASHBOARD) and not faculty.allows_somewhere(P.COMMUNICATION_ANNOUNCE)


def test_unconfigured_institution_gets_the_default_attendance_policy():
    from datetime import UTC, datetime
    from app.modules.campus_operations.domain.model import AttendancePolicy
    policy = AttendancePolicy.default('i', datetime(2026, 1, 1, tzinfo=UTC))
    assert (policy.qr_ttl_seconds, policy.radius_meters, policy.require_device_binding) == (15, 80, True)


def test_who_a_notice_reaches():
    from app.modules.campus_operations.domain.policies import audience_admits, institution_audience_includes
    assert audience_admits('institution', 'admin') and audience_admits('students', 'student')
    assert not audience_admits('students', 'teacher') and not audience_admits('teachers', 'student')
    assert institution_audience_includes('teachers', 'teacher')
    assert not institution_audience_includes('offering', 'student')


def test_upcoming_event_reads_the_clock_only_when_scheduled():
    from app.modules.campus_operations.domain.model import CalendarEvent, CalendarEventState
    now = datetime(2026, 10, 8, tzinfo=UTC)
    def event(state):
        return CalendarEvent('e', 'i', None, None, 'event', 't', '', now, now, None, state, None, 1, 'a', now, now)
    assert event(CalendarEventState.SCHEDULED).is_upcoming(lambda: now)
    assert not event(CalendarEventState.CANCELLED).is_upcoming(lambda: pytest.fail('clock read'))
