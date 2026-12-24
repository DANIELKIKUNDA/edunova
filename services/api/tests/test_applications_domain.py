"""Pure domain rules of candidate applications."""
from datetime import UTC, datetime

import pytest

from app.modules.applications.domain.model import ApplicationState, CandidateApplication, UploadSession
from app.modules.applications.domain.policies import ensure_content_matches_declared_type

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def application(state):
    return CandidateApplication('x', 'a', 'i', 'c', state, 'G', 'F', None, None, None, None, None,
                                None, None, None, 1, NOW, NOW)


def test_only_an_open_dossier_can_be_withdrawn():
    with pytest.raises(ValueError, match='application_not_withdrawable'):
        application(ApplicationState.WITHDRAWN).withdrawn(NOW)
    assert application(ApplicationState.SUBMITTED).withdrawn(NOW).row_version == 2


def test_declared_type_must_match_the_content():
    with pytest.raises(ValueError, match='application_document_signature_mismatch'):
        ensure_content_matches_declared_type('application/pdf', b'not a pdf')


def test_a_chunk_is_replayed_only_with_the_same_content():
    UploadSession.ensure_same_chunk('a', 'a')
    with pytest.raises(ValueError, match='application_upload_chunk_conflict'):
        UploadSession.ensure_same_chunk('a', 'b')
