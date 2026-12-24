"""Graph rules that involve several nodes, or a relation that may be missing."""
from app.modules.knowledge_graph.domain.model import GovernanceState, Origin, RelationKind

DEPENDENCY_KINDS = {RelationKind.PREREQUISITE_OF, RelationKind.DEPENDS_ON}


def ensure_provenance(origin, provenance_sha256):
    """Anything not written by a human must cite its source."""
    if origin != Origin.HUMAN and not provenance_sha256:
        raise ValueError('provenance_required')


def ensure_not_self_relation(source_id, target_id):
    if source_id == target_id:
        raise ValueError('self_relation_forbidden')


def ensure_acyclic(kind, would_cycle):
    """Only dependency relations must stay acyclic; `would_cycle` is asked for those alone."""
    if kind in DEPENDENCY_KINDS and would_cycle():
        raise ValueError('dependency_cycle')


def ensure_publishable(relation, high_stakes):
    if not relation or relation.state != GovernanceState.VALIDATED:
        raise ValueError('validated_relation_required')
    if high_stakes and (not relation.provenance_sha256 or not relation.validated_by):
        raise ValueError('high_stakes_provenance_and_review_required')


def ensure_candidate_is_located(source_locator):
    if not source_locator:
        raise ValueError('source_locator_required')


def ensure_relation_endpoints(source, target):
    if not source or not target:
        raise ValueError('relation_nodes_must_exist')
