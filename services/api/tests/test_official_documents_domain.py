"""Pure tests of the official document rules."""
from types import SimpleNamespace

import pytest

from app.modules.official_documents.domain.model import DocumentState
from app.modules.official_documents.domain.policies import ensure_active_document_revoked, ensure_replaceable, revocation_reason


def test_a_duplicate_is_never_duplicated():
    original = SimpleNamespace(student_id="s", kind="duplicate", state=DocumentState.ISSUED)
    with pytest.raises(ValueError, match="official_document_duplicate_chain_forbidden"):
        ensure_replaceable(original, SimpleNamespace(id="s"), "duplicate")


def test_a_revocation_is_justified():
    assert revocation_reason("  erreur de saisie ") == "erreur de saisie"
    with pytest.raises(ValueError, match="official_document_revocation_reason_invalid"):
        revocation_reason("abc")


def test_only_an_issued_document_is_revoked():
    ensure_active_document_revoked(1)
    with pytest.raises(ValueError, match="official_document_not_active"):
        ensure_active_document_revoked(0)


# --- business values held by the domain
from app.modules.official_documents.domain.policies import could_be_verification_token

def test_short_tokens_are_not_looked_up():
    assert could_be_verification_token('a' * 32) and not could_be_verification_token('a' * 31)


def test_a_revoked_document_is_no_longer_issued():
    from app.modules.official_documents.domain.model import OfficialDocument
    assert OfficialDocument.is_issued.fget(SimpleNamespace(state=DocumentState.ISSUED))
    assert not OfficialDocument.is_issued.fget(SimpleNamespace(state=DocumentState.REVOKED))
