"""Pure tests of the student record rules."""
from datetime import datetime, timezone

import pytest

from app.modules.student_records.domain.model import StudentRecord, StudentState
from app.modules.student_records.domain.policies import ensure_administrative_reason

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def record(state):
    return StudentRecord("id", "i", "a", "M1", "r", "ap", "p", "c", "co", "Ada", "K", None, None,
                         None, None, state, 1, NOW, NOW)


def test_an_archived_student_record_is_final():
    with pytest.raises(ValueError, match="student_invalid_state_transition"):
        record(StudentState.ARCHIVED).change_state("active", NOW)


def test_an_identity_correction_must_change_something():
    with pytest.raises(ValueError, match="student_identity_no_change"):
        record(StudentState.ACTIVE).identity_changes({"given_names": "Ada", "matricule": "M2"})


def test_an_administrative_change_states_its_reason():
    with pytest.raises(ValueError, match="student_administrative_reason_required"):
        ensure_administrative_reason("  a ")


def test_who_manages_student_records():
    from app.modules.student_records.domain.policies import can_manage_records
    assert can_manage_records('academic_admin') and not can_manage_records('faculty_admin')


def test_a_student_only_reads_their_own_dossier():
    from app.modules.student_records.domain.policies import sees_only_own_dossier
    assert sees_only_own_dossier('student') and not sees_only_own_dossier('admin')
