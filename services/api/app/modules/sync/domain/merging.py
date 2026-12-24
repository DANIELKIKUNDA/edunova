"""How one client mutation meets the server copy of an entity."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .model import (
    MergePolicy, MutationOutcome, SyncDisposition, SyncMutation, SyncOperation, SyncRecord,
    merge_monotonic_progress, policy_for,
)


@dataclass(frozen=True)
class StoredEntity:
    """The server copy; its payload is only decoded when a rule needs it."""
    version: int
    deleted: bool
    payload: Callable[[], dict[str, Any]]


@dataclass(frozen=True)
class MergeDecision:
    """APPLIED carries what to write; every other disposition leaves the entity untouched."""
    disposition: SyncDisposition
    reason: str | None = None
    payload: dict[str, Any] | None = None
    deleted: bool = False


def decide_mutation(mutation: SyncMutation, current: StoredEntity | None) -> MergeDecision:
    policy = policy_for(mutation.entity_type).policy
    delete = mutation.operation is SyncOperation.DELETE

    if policy is MergePolicy.APPEND_ONLY and delete:
        return MergeDecision(SyncDisposition.REJECTED, "append_only_entity_cannot_delete")

    if current is None and mutation.base_version not in (None, 0):
        return MergeDecision(SyncDisposition.REJECTED, "base_version_on_missing_entity")

    if policy is MergePolicy.APPEND_ONLY and current is not None:
        if current.payload() == mutation.payload and current.deleted == delete:
            return MergeDecision(SyncDisposition.DUPLICATE, "append_event_already_present")
        return MergeDecision(SyncDisposition.CONFLICT, "append_only_entity_is_immutable")

    if current is not None and policy is MergePolicy.OPTIMISTIC:
        if mutation.base_version is None or mutation.base_version != current.version:
            return MergeDecision(SyncDisposition.CONFLICT, "base_version_mismatch")

    if delete:
        return MergeDecision(SyncDisposition.APPLIED, payload={}, deleted=True)
    if current is not None and policy is MergePolicy.MONOTONIC_PROGRESS:
        return MergeDecision(SyncDisposition.APPLIED,
                             payload=merge_monotonic_progress(current.payload(), mutation.payload))
    return MergeDecision(SyncDisposition.APPLIED, payload=dict(mutation.payload))


def replayed_outcome(mutation_id: str, original: SyncDisposition, *, record: SyncRecord | None,
                     canonical: SyncRecord | None, reason: str | None) -> MutationOutcome:
    """Replaying the same mutation must reproduce its semantic result.

    This is critical when the first HTTP response was lost after commit.
    """
    return MutationOutcome(
        mutation_id,
        original if original in (SyncDisposition.CONFLICT, SyncDisposition.REJECTED) else SyncDisposition.DUPLICATE,
        record=record,
        canonical=canonical,
        reason=reason or "mutation_already_applied",
    )
