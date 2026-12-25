"""Explainable teaching-support rules over aggregated signals."""
from app.modules.pedagogical_intelligence.domain.model import LearningSignal, TeachingInsight, PedagogicalReport


# Below this group size an aggregate would expose individuals or mean nothing.
MIN_AGGREGATE_LEARNERS = 3
# Campus roles (their string values) that may read every course's evidence.
INSTITUTION_WIDE_ROLES = frozenset({'owner', 'rector', 'admin', 'academic_admin'})
_PRIORITY_ORDER = {'high': 0, 'watch': 1, 'normal': 2, 'unassessed': 3}
_LAST_PRIORITY = 9
_UNCERTAIN_INTEGRITY = frozenset({'legacy_unverified', 'mixed_verified_and_legacy'})
_UNCERTAIN_PROVENANCE = frozenset({'contains_retrospective_mapping', 'unknown'})
_PRUDENCE_NOTE = ' Les détails historiques de la notation et/ou la datation de la cartographie pédagogique ne sont pas pleinement garantis : interprétation prudente requise.'


def sees_every_offering(role) -> bool:
    return role in INSTITUTION_WIDE_ROLES


def is_faculty_scoped(role) -> bool:
    return role == 'faculty_admin'


def teaches_offering(role, assignment) -> bool:
    return bool(role == 'teacher' and assignment and assignment.active)


def suppress_small_cell(signal) -> dict:
    """Course-level results also require a minimum aggregate cell size."""
    if signal['learner_count'] < MIN_AGGREGATE_LEARNERS or signal['assessed_count'] < MIN_AGGREGATE_LEARNERS:
        return {**signal, 'mean_score': None, 'failure_count': 0, 'attendance_rate': None,
                'evidence': ({'evidence_count': None, 'evidence_hash': None},),
                'aggregate_suppressed': True}
    return {**signal, 'aggregate_suppressed': False}


def with_evidence_caution(row, insight) -> dict:
    """Unproven grading detail or mapping history caps the confidence of an insight."""
    if (row.get('evidence_integrity') in _UNCERTAIN_INTEGRITY
            or row.get('mapping_provenance') in _UNCERTAIN_PROVENANCE):
        return {**insight, 'confidence': 'low', 'reason': insight['reason'] + _PRUDENCE_NOTE}
    return insight


def prioritized_objective(row) -> dict:
    """An objective with no assessed learner is unassessed, whatever the insight says."""
    insight = row.get('insight') or {}
    coverage = (row.get('assessed_count', 0) / row.get('learner_count', 1)) if row.get('learner_count') else 0.0
    priority = 'unassessed' if row.get('assessed_count', 0) == 0 else insight.get('level', 'unassessed')
    return {**row, 'coverage': coverage, 'priority': priority}


def priority_rank(objective) -> tuple:
    return (_PRIORITY_ORDER.get(objective['priority'], _LAST_PRIORITY), objective.get('objective_id', ''))


def needs_action(objective) -> bool:
    return bool(objective.get('insight') and objective['priority'] in {'high', 'watch', 'unassessed'})


class PedagogicalIntelligenceService:
    """Explainable teaching-support rules. Never diagnoses learners or automates grading."""
    def analyze(self, signals:list[LearningSignal]) -> PedagogicalReport:
        insights=[]
        for s in signals:
            s.ensure_consistent()
            coverage=s.assessed_count/s.learner_count
            evidence=[f'learners={s.learner_count}',f'assessed={s.assessed_count}',f'coverage={coverage:.2f}']
            if s.assessed_count>=MIN_AGGREGATE_LEARNERS and s.mean_score is not None:evidence.append(f'mean_score={s.mean_score:.2f}')
            if s.assessed_count>=MIN_AGGREGATE_LEARNERS:evidence.append(f'failure_rate={s.failure_count/s.assessed_count:.2f}')
            if s.assessed_count>=MIN_AGGREGATE_LEARNERS and s.attendance_rate is not None:evidence.append(f'attendance_rate={s.attendance_rate:.2f}')
            confidence='high' if s.assessed_count>=10 and coverage>=.8 else 'medium' if s.assessed_count>=5 and coverage>=.6 else 'low'
            if s.assessed_count < MIN_AGGREGATE_LEARNERS:
                insights.append(TeachingInsight(s.objective_id,'watch','collect_more_evidence','Moins de trois apprenants évalués : données agrégées insuffisantes pour qualifier le groupe.',tuple(evidence),'low'));continue
            if coverage < .5:
                insights.append(TeachingInsight(s.objective_id,'watch','collect_more_evidence','Moins de la moitié du groupe dispose de preuves évaluées; ne pas conclure sur la maîtrise.',tuple(evidence),confidence));continue
            failure_rate=s.failure_count/s.assessed_count if s.assessed_count else 0
            weak=(s.mean_score is not None and s.mean_score<60) or failure_rate>=.4
            if weak:
                insights.append(TeachingInsight(s.objective_id,'high','reteach_and_check','Les preuves agrégées indiquent une difficulté collective; reprendre l’objectif puis effectuer une vérification formative.',tuple(evidence),confidence))
            elif s.attendance_rate is not None and s.attendance_rate<70:
                insights.append(TeachingInsight(s.objective_id,'watch','address_participation','Les acquis disponibles ne suffisent pas à ignorer une faible participation; vérifier l’accès et l’assiduité avant d’adapter le contenu.',tuple(evidence),confidence))
            else:
                insights.append(TeachingInsight(s.objective_id,'normal','continue_and_monitor','Aucun signal collectif fort ne justifie une remédiation générale; poursuivre et surveiller les prochaines preuves.',tuple(evidence),confidence))
        return PedagogicalReport('deterministic_pedagogical_rules_v1',False,len(signals),tuple(insights))


def ensure_objective_named(objective_id, title):
    if not objective_id.strip() or not title.strip():
        raise ValueError('pedintel_objective_required')
