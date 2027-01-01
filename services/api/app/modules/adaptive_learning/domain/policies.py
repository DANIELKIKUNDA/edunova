"""How learning evidence becomes mastery, readiness, gaps and next actions.

Progress, errors, review cards, sessions and exam plans are passed in as read from the learning context.
"""
from collections import Counter, defaultdict

from app.modules.adaptive_learning.domain.model import (
    AdaptiveDecision, ExamReadiness, IntelligenceProfile, KnowledgeGap, confidence_for, risk_for)

# How much evidence is looked at.
UNRESOLVED_ERROR_WINDOW = 500
REVIEW_CARD_WINDOW = 500
RECENT_SESSION_WINDOW = 60

# Chapter mastery: stage, completion and (only when assessed) accuracy.
STAGE_SCORE = {'not_started': 0, 'viewed': 20, 'studied': 45, 'practiced': 65, 'assessed': 82, 'mastered': 100}
FULL_SCORE = 100
STAGE_WEIGHT = .45
COMPLETION_WEIGHT = 20
ASSESSMENT_WEIGHT = 35

# Consistency from completed sessions.
POINTS_PER_ACTIVE_DAY = 12
POINTS_PER_COMPLETED_SESSION = 3
SESSION_POINTS_CAP = 28

# Readiness: mastery and consistency, less the pending debt.
READINESS_MASTERY_WEIGHT = .72
READINESS_CONSISTENCY_WEIGHT = .28
POINTS_PER_UNRESOLVED_ERROR = 4
ERROR_PENALTY_CAP = 30
POINTS_PER_DUE_CARD = 2
DUE_CARD_PENALTY_CAP = 20

# Knowledge gaps.
SEVERITY_PER_ERROR = 15
ERROR_SEVERITY_CAP = 45
TARGET_ACCURACY = .7
ACCURACY_SEVERITY_FACTOR = 50
NO_PRACTICE_SEVERITY = 15
NO_ASSESSMENT_SEVERITY = 20
GAP_SEVERITY_THRESHOLD = 20
MAX_SEVERITY = 100

# Exams.
AT_RISK_COURSE_MASTERY = 65
EXAM_FOCUS_MAX_MINUTES = 45

MAX_DECISIONS = 12
MAX_GAPS = 12


def chapter_mastery(progress):
    assessment_quality = (progress.accuracy * ASSESSMENT_WEIGHT if progress.total_answers else 0)
    assessment_weight = ASSESSMENT_WEIGHT if progress.total_answers else 0
    base = STAGE_SCORE[progress.stage.value] * STAGE_WEIGHT + progress.completion_ratio * COMPLETION_WEIGHT + assessment_quality
    denom = STAGE_WEIGHT * FULL_SCORE + COMPLETION_WEIGHT + assessment_weight
    return min(FULL_SCORE, base / (denom or 1) * FULL_SCORE)


def consistency_score(sessions):
    completed = [x for x in sessions if x.state.value == 'completed']
    active_days = len({x.updated_at.date() for x in completed})
    return min(FULL_SCORE, active_days * POINTS_PER_ACTIVE_DAY + min(SESSION_POINTS_CAP, len(completed) * POINTS_PER_COMPLETED_SESSION))


def readiness_score(mastery, consistency, unresolved_errors, due_cards):
    return max(0, min(FULL_SCORE, mastery * READINESS_MASTERY_WEIGHT + consistency * READINESS_CONSISTENCY_WEIGHT
                      - min(ERROR_PENALTY_CAP, unresolved_errors * POINTS_PER_UNRESOLVED_ERROR)
                      - min(DUE_CARD_PENALTY_CAP, due_cards * POINTS_PER_DUE_CARD)))


def resume_decision(active):
    return AdaptiveDecision('resume', 120, active.course_id, active.chapter_id, 'Une session interrompue peut être reprise exactement où elle s’est arrêtée.', ('session_open',), 15, .99, 'now', 'Préserver la continuité d’apprentissage')


def knowledge_gap(progress, errors):
    """The gap of a chapter, or None when it is not severe enough to report."""
    sev = 0
    ev = []
    if errors:
        sev += min(ERROR_SEVERITY_CAP, errors * SEVERITY_PER_ERROR)
        ev.append(f'errors={errors}')
    if progress.total_answers and progress.accuracy < TARGET_ACCURACY:
        sev += round((TARGET_ACCURACY - progress.accuracy) * ACCURACY_SEVERITY_FACTOR)
        ev.append(f'accuracy={progress.accuracy:.2f}')
    if progress.practice_attempts == 0:
        sev += NO_PRACTICE_SEVERITY
        ev.append('practice=0')
    if progress.assessment_attempts == 0:
        sev += NO_ASSESSMENT_SEVERITY
        ev.append('assessment=0')
    if sev < GAP_SEVERITY_THRESHOLD:
        return None
    return KnowledgeGap(progress.course_id, progress.chapter_id, min(MAX_SEVERITY, sev), 'Lacune à consolider', tuple(ev), 'error_repair' if errors else 'practice')


def chapter_decision(progress, errors, due):
    """At most one next action per chapter: repair, then review, then assess, then practise."""
    key = (progress.course_id, progress.chapter_id)
    if errors:
        return AdaptiveDecision('error_repair', 110, *key, f'{errors} erreur(s) non résolue(s) fragilisent ce chapitre.', (f'errors={errors}', f'accuracy={progress.accuracy:.2f}'), 20, .95, 'now', 'Réduire les erreurs récurrentes', 'error_due')
    if due:
        return AdaptiveDecision('spaced_review', 95, *key, f'{due} flashcard(s) sont arrivées à échéance.', (f'due={due}',), 12, .96, 'today', 'Renforcer la rétention à long terme', 'spaced_repetition_due')
    if progress.assessment_attempts == 0 and progress.stage.value in {'studied', 'practiced'}:
        return AdaptiveDecision('assess', 80, *key, 'Ce chapitre a été étudié mais pas encore évalué.', (f'stage={progress.stage.value}',), 15, .86, 'soon', 'Mesurer les acquis')
    if progress.practice_attempts == 0 and progress.stage.value in {'viewed', 'studied'}:
        return AdaptiveDecision('practice', 70, *key, 'La consultation seule ne prouve pas la maîtrise.', (f'stage={progress.stage.value}',), 20, .84, 'soon', 'Transformer la lecture en pratique active')
    return None


def exam_outlook(plans, mastery_by_course, now):
    """Readiness of each active, upcoming exam plan and the focus it calls for."""
    exams = []
    decisions = []
    for p in plans:
        if p.state.value != 'active' or p.exam_at <= now:
            continue
        days = max(1, (p.exam_at - now).days)
        scores = [sum(mastery_by_course[c]) / len(mastery_by_course[c]) for c in p.course_ids if mastery_by_course[c]]
        er = sum(scores) / len(scores) if scores else 0
        risks = tuple(c for c in p.course_ids if not mastery_by_course[c] or sum(mastery_by_course[c]) / len(mastery_by_course[c]) < AT_RISK_COURSE_MASTERY)
        exams.append(ExamReadiness(p.id, p.title, p.exam_at.isoformat(), days, round(er, 1), p.daily_minutes, risks))
        if risks:
            decisions.append(AdaptiveDecision('exam_focus', 105, risks[0], None, f'{len(risks)} matière(s) nécessitent une consolidation avant « {p.title} ».', (f'days_remaining={days}', f'at_risk_courses={len(risks)}'), min(EXAM_FOCUS_MAX_MINUTES, p.daily_minutes), .9 if scores else .65, 'today', 'Améliorer la préparation à l’examen', 'exam_plan'))
    return exams, decisions


def build_profile(progress, unresolved_errors, review_cards, sessions, active_session, exam_plans, now):
    errors = Counter((x.course_id, x.chapter_id) for x in unresolved_errors)
    due = Counter((x.course_id, x.chapter_id) for x in review_cards if x.due_at <= now)
    assessed = sum(x.assessment_attempts > 0 for x in progress)
    confidence_evidence = len(progress) + assessed + len(unresolved_errors) + sum(x.repetitions > 0 for x in review_cards)
    evidence = len(progress)
    weighted = [chapter_mastery(x) for x in progress]
    mastery = sum(weighted) / len(weighted) if weighted else 0
    consistency = consistency_score(sessions)
    readiness = readiness_score(mastery, consistency, len(unresolved_errors), sum(due.values()))
    ds = []
    if active_session:
        ds.append(resume_decision(active_session))
    gaps = []
    for x in progress:
        key = (x.course_id, x.chapter_id)
        gap = knowledge_gap(x, errors[key])
        if gap:
            gaps.append(gap)
        decision = chapter_decision(x, errors[key], due[key])
        if decision:
            ds.append(decision)
    mastery_by_course = defaultdict(list)
    for x, w in zip(progress, weighted):
        mastery_by_course[x.course_id].append(w)
    exams, focus = exam_outlook(exam_plans, mastery_by_course, now)
    ds.extend(focus)
    conf = confidence_for(confidence_evidence, assessed)
    return IntelligenceProfile(round(mastery, 1), round(readiness, 1), round(consistency, 1), risk_for(readiness, evidence), evidence,
                               tuple(sorted(ds, key=lambda x: -x.priority)[:MAX_DECISIONS]), conf,
                               tuple(sorted(gaps, key=lambda x: -x.severity)[:MAX_GAPS]), tuple(exams))
