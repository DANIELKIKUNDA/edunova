"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ConceptView:
    id: Any
    tenant_id: Any
    kind: Any
    label: Any
    description: Any
    course_id: Any
    source_revision_id: Any
    source_locator: Any
    provenance_sha256: Any
    state: Any
    origin: Any
    version: Any
    created_at: Any
    updated_at: Any


@dataclass(frozen=True)
class RelationView:
    id: Any
    tenant_id: Any
    source_id: Any
    target_id: Any
    kind: Any
    rationale: Any
    confidence: Any
    state: Any
    origin: Any
    source_revision_id: Any
    provenance_sha256: Any
    version: Any
    created_by: Any
    validated_by: Any
    created_at: Any
    updated_at: Any
