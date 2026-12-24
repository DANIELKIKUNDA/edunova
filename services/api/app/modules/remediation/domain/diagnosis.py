"""How a learner's difficulty is measured, explained and treated."""
from __future__ import annotations

from .model import (PRACTICE_SUCCESS_SCORE, Misconception, RemediationEventType, RemediationStep, RemediationStepType,
                    RootCause, TutorDecision, TutorIntervention)

# How much history each analysis looks at.
DIAGNOSIS_ERROR_WINDOW = 500
STRATEGY_HISTORY_WINDOW = 200
DASHBOARD_MISCONCEPTION_LIMIT = 50
DASHBOARD_PATH_LIMIT = 20
DASHBOARD_EVENT_WINDOW = 500
DASHBOARD_PRIORITY_COUNT = 5

# Severity of a difficulty, 0 to 100.
MAX_SEVERITY = 100
SEVERITY_PER_ERROR = 18
EXPECTED_ACCURACY = 70
UNASSESSED_PENALTY = 20
MIN_DIAGNOSED_SEVERITY = 20

# Below this accuracy a practised notion is worked at the "analyze" level.
ANALYZE_BELOW_ACCURACY = 60

# Confidence in the diagnosis: it grows with evidence and never reaches certainty.
MAX_CONFIDENCE = 95
BASE_CONFIDENCE = 35
MAX_ANSWER_CONFIDENCE = 30
CONFIDENCE_PER_ANSWER = 3
MAX_ERROR_CONFIDENCE = 20
CONFIDENCE_PER_ERROR = 5
ASSESSED_CONFIDENCE_BONUS = 10

# Root cause thresholds.
MIN_ANSWERS_FOR_CAUSE = 3
MISCONCEPTION_MIN_ERRORS = 3
MISCONCEPTION_BELOW_ACCURACY = 65
PROCEDURAL_BELOW_ACCURACY = 55
TRANSFER_BELOW_ACCURACY = 70

# Tutoring level and hints.
EASY_BELOW_CONFIDENCE = 55
HARD_FROM_SEVERITY = 70
HINTS_AT_FIRST_LEVEL = 3
HINTS_ABOVE_FIRST_LEVEL = 2

# A strategy is reused once it has enough attempts and succeeds often enough.
PROVEN_MIN_ATTEMPTS = 3
PROVEN_MIN_SUCCESS_RATE = .67

INTERVENTION_BY_CAUSE = {
    RootCause.MISCONCEPTION: TutorIntervention.CONTRAST_CASES,
    RootCause.PROCEDURAL: TutorIntervention.WORKED_EXAMPLE,
    RootCause.TRANSFER: TutorIntervention.TRANSFER,
    RootCause.RETRIEVAL: TutorIntervention.RETRIEVAL,
    RootCause.KNOWLEDGE_GAP: TutorIntervention.CONCEPT_REBUILD,
    RootCause.CARELESSNESS: TutorIntervention.REFLECTION,
    RootCause.INSUFFICIENT_EVIDENCE: TutorIntervention.RETRIEVAL,
}


def accuracy_percent(progress):
    """None until the learner has answered something."""
    return round(progress.accuracy * 100) if progress.total_answers else None


def severity_of(error_count, accuracy, assessment_attempts):
    return min(MAX_SEVERITY,
               (error_count * SEVERITY_PER_ERROR)
               + (0 if accuracy is None else max(0, EXPECTED_ACCURACY - accuracy))
               + (UNASSESSED_PENALTY if assessment_attempts == 0 else 0))


def is_worth_diagnosing(severity):
    return not severity < MIN_DIAGNOSED_SEVERITY


def bloom_gap_for(practice_attempts, accuracy):
    if practice_attempts == 0:
        return 'apply'
    return 'analyze' if accuracy is not None and accuracy < ANALYZE_BELOW_ACCURACY else 'understand'


def diagnosis_confidence(total_answers, error_count, assessment_attempts):
    return min(MAX_CONFIDENCE,
               BASE_CONFIDENCE
               + min(MAX_ANSWER_CONFIDENCE, total_answers * CONFIDENCE_PER_ANSWER)
               + min(MAX_ERROR_CONFIDENCE, error_count * CONFIDENCE_PER_ERROR)
               + (ASSESSED_CONFIDENCE_BONUS if assessment_attempts else 0))


def root_cause_of(progress, errors, accuracy):
    if progress.total_answers < MIN_ANSWERS_FOR_CAUSE:
        return RootCause.INSUFFICIENT_EVIDENCE
    if len(errors) >= MISCONCEPTION_MIN_ERRORS and accuracy is not None and accuracy < MISCONCEPTION_BELOW_ACCURACY:
        return RootCause.MISCONCEPTION
    if progress.practice_attempts == 0:
        return RootCause.RETRIEVAL
    if accuracy is not None and accuracy < PROCEDURAL_BELOW_ACCURACY:
        return RootCause.PROCEDURAL
    if progress.assessment_attempts and accuracy is not None and accuracy < TRANSFER_BELOW_ACCURACY:
        return RootCause.TRANSFER
    return RootCause.KNOWLEDGE_GAP


def misconception_label(cause):
    return 'Hypothèse de misconception persistante' if cause == RootCause.MISCONCEPTION else 'Acquis à consolider'


def decide_tutoring(misconception: Misconception, history) -> TutorDecision:
    """Intervention by root cause, unless this learner's own history proves a better one."""
    m = misconception
    level = 1 if m.confidence < EASY_BELOW_CONFIDENCE else 2 if m.severity < HARD_FROM_SEVERITY else 3
    intervention = INTERVENTION_BY_CAUSE[m.root_cause]
    reasons = (f'cause={m.root_cause.value}', f'severity={m.severity}', f'confidence={m.confidence}',
               f'bloom_gap={m.bloom_gap}')
    scores = {}
    for event in history:
        if event.kind == RemediationEventType.PRACTICE_RECORDED and event.payload.get('root_cause') == m.root_cause.value:
            used = event.payload.get('intervention')
            ok = event.payload.get('success', False)
            scores.setdefault(used, [0, 0])
            scores[used][0] += 1
            scores[used][1] += 1 if ok else 0
    proven = [(ok / n, iv, n) for iv, (n, ok) in scores.items() if n >= PROVEN_MIN_ATTEMPTS]
    if proven:
        rate, iv, n = max(proven)
        if rate >= PROVEN_MIN_SUCCESS_RATE:
            intervention = TutorIntervention(iv)
            reasons = reasons + (f'personal_history={n}', f'personal_success_rate={rate:.2f}')
    hints = HINTS_AT_FIRST_LEVEL if level == 1 else HINTS_ABOVE_FIRST_LEVEL
    return TutorDecision(intervention, level, m.bloom_gap, reasons, hints, True)


def remediation_steps(bloom_gap, intervention):
    """The six-step path: diagnose, explain, compare, practise, transfer, verify."""
    src = 'Utiliser exclusivement le contenu validé et sa provenance.'
    return (RemediationStep(1,RemediationStepType.DIAGNOSE,'Comprendre mon raisonnement','Faire expliciter la démarche avant de corriger; distinguer erreur stable, oubli et manque de preuve.',5,bloom_gap,'L’étudiant peut expliquer où son raisonnement diverge.',TutorIntervention.REFLECTION),RemediationStep(2,RemediationStepType.EXPLAIN,'Reconstruire le modèle mental',f'Micro-leçon ciblée. {src}',8,'understand','Reformuler et prédire une conséquence.',intervention),RemediationStep(3,RemediationStepType.WORKED_EXAMPLE,'Comparer des raisonnements','Exemple expert + contre-exemple plausible; masquer progressivement les étapes.',8,'apply','Justifier chaque décision avant révélation.',TutorIntervention.FADING),RemediationStep(4,RemediationStepType.PRACTICE,'Pratique adaptative','Nouvel item; indices progressifs, jamais la réponse finale avant engagement.',10,'apply',f'≥{PRACTICE_SUCCESS_SCORE} % avec au plus un indice.',intervention),RemediationStep(5,RemediationStepType.TRANSFER,'Prouver le transfert','Contexte superficiellement différent, même principe profond; aucun item initial recopié.',10,'analyze','≥75 % sur situation nouvelle.',TutorIntervention.TRANSFER),RemediationStep(6,RemediationStepType.REASSESS,'Vérification indépendante','Items indépendants et sourcés; mesure sans aide.',8,bloom_gap,'≥75 % et gain suffisant.',TutorIntervention.RETRIEVAL))
