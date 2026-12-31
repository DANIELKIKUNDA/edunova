"""Pure domain rules of the admissions center."""
from datetime import UTC, datetime

import pytest

from app.modules.admissions_center.domain.model import AdmissionCommittee, AdmissionReview, ReviewState

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def review(state=ReviewState.IN_REVIEW):
    return AdmissionReview('r', 'a', 'i', state, None, None, 1, NOW, NOW)


def test_admission_requires_a_complete_file():
    with pytest.raises(ValueError, match='admission_review_not_decidable'):
        review().decided(ReviewState.ADMITTED, None, NOW)
    assert review(ReviewState.COMPLETE).decided(ReviewState.ADMITTED, None, NOW).decided_at == NOW


def test_quorum_counts_the_chair_once():
    with pytest.raises(ValueError, match='admission_committee_quorum_exceeds_members'):
        AdmissionCommittee.convene('c', 'i', 'k', 'n', 'chair', ['chair'], 2, NOW)


def test_faculty_admins_handle_files_but_do_not_convene_committees():
    from app.modules.access_control.domain.catalog import DEFAULTS, Permission as P
    for role in ('faculty_admin', 'registrar'):
        assert P.ADMISSIONS_COMPLETE in DEFAULTS[role]
        assert not {P.ADMISSIONS_DECIDE, P.ADMISSIONS_COMMITTEE} & DEFAULTS[role]
    assert P.ADMISSIONS_VOTE not in DEFAULTS['registrar']


def test_admission_and_correction_predicates():
    from app.modules.admissions_center.domain.model import is_admission

    assert is_admission('admitted') and not is_admission('refused')
    with pytest.raises(ValueError):
        is_admission('unknown')
    assert review(ReviewState.ADMITTED).is_admitted and not review().is_admitted
    assert review(ReviewState.CORRECTION_REQUIRED).requires_correction
