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


def test_distant_prerequisites_weigh_less_but_never_nothing():
    from app.modules.knowledge_graph.domain.policies import mastery_action, root_cause_score

    assert (root_cause_score(1), root_cause_score(20)) == (88, 10)
    assert (mastery_action(0.69), mastery_action(0.7)) == ("review", "verify")
