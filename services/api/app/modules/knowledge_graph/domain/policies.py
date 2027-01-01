"""Graph rules that involve several nodes, or a relation that may be missing."""
from app.modules.knowledge_graph.domain.model import ExtractionState, GovernanceState, NodeKind, Origin, RelationKind

DEPENDENCY_KINDS = {RelationKind.PREREQUISITE_OF, RelationKind.DEPENDS_ON}
# Relations a new dependency must not loop back through.
CYCLE_CHECKED_STATES = {GovernanceState.VALIDATED, GovernanceState.PUBLISHED}
# Publishing must not close a loop with what learners already see.
PUBLICATION_CYCLE_STATES = {GovernanceState.PUBLISHED}
# Extraction candidates still waiting for a human decision.
PENDING_REVIEW_STATES = {ExtractionState.DRAFT, ExtractionState.IN_REVIEW}
# Node kinds expected to be linked to the rest of the graph.
LINKABLE_NODE_KINDS = {NodeKind.CONCEPT, NodeKind.SUBCONCEPT}

# How far dependencies are followed.
DEFAULT_WALK_DEPTH = 5
MAX_WALK_DEPTH = 8
ASSESSMENT_PREREQUISITE_DEPTH = 2
ASSESSMENT_TRANSFER_DEPTH = 1

# A weak prerequisite explains less the further away it is, but never nothing.
ROOT_CAUSE_TOP_SCORE = 100
ROOT_CAUSE_DISTANCE_PENALTY = 12
ROOT_CAUSE_MIN_SCORE = 10

REVIEW_BELOW_MASTERY = 0.7
MAX_CONFIDENCE = 100


def root_cause_score(distance):
    return max(ROOT_CAUSE_MIN_SCORE, ROOT_CAUSE_TOP_SCORE - distance * ROOT_CAUSE_DISTANCE_PENALTY)


def bounded_mastery(value):
    return max(0.0, min(1.0, value))


def mastery_action(mastery):
    return 'review' if mastery < REVIEW_BELOW_MASTERY else 'verify'


def bounded_confidence(confidence):
    return max(0, min(MAX_CONFIDENCE, confidence))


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


# Concepts belong to the editorial team, not to whoever typed them: one member writes,
# another reviews, a publisher releases. Role values are the editorial team's.
EDITORIAL_TENANT = 'editorial-team'
GRAPH_ROLES = {
    'write': frozenset({'editor'}),
    'review': frozenset({'reviewer'}),
    'publish': frozenset({'publisher'}),
    'read': frozenset({'editor', 'reviewer', 'publisher'}),
}


def ensure_graph_role(role: str, action: str) -> None:
    if role != 'owner' and role not in GRAPH_ROLES[action]:
        raise PermissionError('editorial_role_denied')
