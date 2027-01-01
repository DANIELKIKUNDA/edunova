import pytest

from app.modules.sync.domain.model import policy_for
from app.modules.sync.domain.payload_rules import validate_sync_payload
from app.modules.sync.domain.policies import ensure_unique_in_batch
from datetime import UTC, datetime
from types import SimpleNamespace

from app.modules.sync.domain.merging import StoredEntity, decide_mutation, replayed_outcome
from app.modules.sync.domain.model import SyncDisposition, SyncMutation, SyncOperation
from app.modules.sync.domain.policies import acknowledged_cursor, compaction_floor, ensure_device_id_free, ensure_device_usable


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


def _mutation(entity_type, payload, base_version=None, operation=SyncOperation.UPSERT):
    return SyncMutation("m", entity_type, "e", operation, payload, base_version, datetime(2026, 1, 1, tzinfo=UTC))


def test_only_the_owner_s_live_device_syncs():
    with pytest.raises(ValueError, match="device_id_already_registered"):
        ensure_device_id_free(SimpleNamespace(account_id="other"), "me")
    with pytest.raises(ValueError, match="sync_device_not_registered"):
        ensure_device_usable(None, "me")
    with pytest.raises(ValueError, match="sync_device_revoked"):
        ensure_device_usable(SimpleNamespace(account_id="me", revoked_at=1), "me")


def test_cursor_and_retention():
    assert acknowledged_cursor(5, 3, 9) == 5
    with pytest.raises(ValueError, match="sync_ack_cursor_ahead"):
        acknowledged_cursor(5, 10, 9)
    assert compaction_floor(0, [80, 70], 100, 50) == 20
    assert compaction_floor(40, [], 60, 50) == 40


def test_a_stale_write_conflicts_and_progress_never_regresses():
    stored = StoredEntity(2, False, lambda: {"page": 9})
    assert decide_mutation(_mutation("calendar_event", {}, 1), stored).reason == "base_version_mismatch"
    assert decide_mutation(_mutation("reading_progress", {"page": 3}), stored).payload == {"page": 9}
    assert decide_mutation(_mutation("quiz_answer", {}, operation=SyncOperation.DELETE), None).disposition \
        is SyncDisposition.REJECTED


def test_a_replay_keeps_a_conflict_a_conflict():
    for original, replayed in ((SyncDisposition.CONFLICT, SyncDisposition.CONFLICT),
                               (SyncDisposition.APPLIED, SyncDisposition.DUPLICATE)):
        assert replayed_outcome("m", original, record=None, canonical=None, reason=None).disposition is replayed


# --- business values held by the domain
from app.modules.sync.domain.policies import MAX_PULL_PAGE, MAX_PUSH_BATCH, bounded_page_limit

def test_batch_and_page_limits():
    assert (MAX_PUSH_BATCH, MAX_PULL_PAGE) == (100, 500)
    assert (bounded_page_limit(0), bounded_page_limit(9999)) == (1, 500)
