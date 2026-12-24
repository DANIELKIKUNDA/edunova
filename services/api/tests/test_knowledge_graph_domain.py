import pytest

from app.modules.knowledge_graph.domain.model import Origin, RelationKind
from app.modules.knowledge_graph.domain.policies import ensure_acyclic, ensure_provenance


def test_machine_content_needs_provenance():
    with pytest.raises(ValueError, match="provenance_required"):
        ensure_provenance(Origin.AI_PROPOSAL, None)


def test_only_dependencies_must_stay_acyclic():
    ensure_acyclic(RelationKind.EXPLAINS, lambda: True)
    with pytest.raises(ValueError, match="dependency_cycle"):
        ensure_acyclic(RelationKind.DEPENDS_ON, lambda: True)
