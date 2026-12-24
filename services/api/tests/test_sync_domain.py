import pytest

from app.modules.sync.domain.model import policy_for
from app.modules.sync.domain.payload_rules import validate_sync_payload
from app.modules.sync.domain.policies import ensure_unique_in_batch


def test_private_data_cannot_be_pushed():
    with pytest.raises(ValueError, match="local_only_entity_cannot_sync"):
        policy_for("personal_document").ensure_pushable()
    with pytest.raises(ValueError, match="private_local_field_cannot_sync"):
        validate_sync_payload("study_session", {"nested": [{"filePath": "x"}]})


def test_mutation_id_is_unique_in_a_batch():
    seen = set()
    ensure_unique_in_batch("m", seen)
    with pytest.raises(ValueError, match="duplicate_mutation_id_in_batch"):
        ensure_unique_in_batch("m", seen)
