from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as Obj

import pytest

from app.modules.campus_operations.domain.model import AttendanceSession, AttendanceSessionState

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
