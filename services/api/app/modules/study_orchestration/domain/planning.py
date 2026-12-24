"""Fitting adaptive study decisions into a learner's free time."""
from datetime import time, datetime, timedelta

from app.modules.study_orchestration.domain.model import DailyPlan, PlanSource, StudyPlanItem

# A slot or a session shorter than this is not worth planning.
MIN_SESSION_MINUTES = 10
MAX_REPLAN_DAYS = 14

_SOURCE_BY_ACTION = {'exam_focus': PlanSource.EXAM, 'error_repair': PlanSource.ERROR, 'spaced_review': PlanSource.REVIEW}
_LABEL_BY_ACTION = {'resume': 'Reprendre votre session', 'error_repair': 'Corriger les erreurs', 'spaced_review': 'Révision espacée',
                    'exam_focus': 'Préparation examen', 'assess': 'S’évaluer', 'practice': 'Pratiquer'}
_DEFAULT_LABEL = 'Étudier'


def replan_horizon(days: int) -> int:
    return max(1, min(days, MAX_REPLAN_DAYS))


def free_slots(preferences, day, busy, tz) -> list:
    """The parts of the study window that no busy block covers."""
    start, end = preferences.study_window(day, tz)
    blocks = sorted([(max(start, b.starts_at.astimezone(tz)), min(end, b.ends_at.astimezone(tz))) for b in busy
                     if b.ends_at.astimezone(tz) > start and b.starts_at.astimezone(tz) < end])
    slots = []
    cur = start
    for bs, be in blocks:
        if bs > cur:
            slots.append((cur, bs))
        cur = max(cur, be)
    if cur < end:
        slots.append((cur, end))
    return slots


def rest_day_plan(day, now) -> DailyPlan:
    return DailyPlan(day, (), 0, 0, 0, ('Week-end désactivé dans vos préférences.',), now)


def day_capacity(preferences, slots) -> int:
    """Free minutes of the day, bounded by the learner's daily limit."""
    free = sum(int((b - a).total_seconds() // 60) for a, b in slots)
    return max(0, min(preferences.daily_limit_minutes, free))


def kept_day_plan(day, preferences, slots, items, now) -> DailyPlan:
    """An existing plan is only rebuilt on request: what the learner saw and did stays."""
    planned = sum(x.minutes for x in items if x.is_planned)
    return DailyPlan(day, tuple(items), planned, day_capacity(preferences, slots), 0,
                     ('Plan existant conservé ; demandez une regénération pour le remplacer.',), now)


def build_day_plan(*, account_id, day, tz, preferences, busy, slots, decisions, new_id, now) -> DailyPlan:
    """Highest priority first, within the free slots and the daily limit; the rest overflows."""
    day_start = datetime.combine(day, time(0), tz)
    capacity = day_capacity(preferences, slots)
    candidates = [(dec.priority, dec.minutes, dec.course_id, dec.chapter_id, dec.action, dec.reason, dec.expected_outcome,
                   _SOURCE_BY_ACTION.get(dec.action, PlanSource.ADAPTIVE)) for dec in decisions]
    candidates.sort(key=lambda x: (-x[0], x[2], x[4]))
    items = []
    used = 0
    slot_i = 0
    cursor = slots[0][0] if slots else day_start
    overflow = 0
    for pri, mins, course, ch, action, reason, outcome, source in candidates:
        requested = max(MIN_SESSION_MINUTES, min(mins, preferences.session_max_minutes))
        remaining = requested
        if used >= capacity:
            overflow += requested
            continue
        requested = min(requested, capacity - used)
        remaining = requested
        while remaining and slot_i < len(slots):
            ss, se = slots[slot_i]
            cursor = max(cursor, ss)
            available = int((se - cursor).total_seconds() // 60)
            if available < MIN_SESSION_MINUTES:
                slot_i += 1
                cursor = slots[slot_i][0] if slot_i < len(slots) else cursor
                continue
            take = min(remaining, available, preferences.session_max_minutes)
            end = cursor + timedelta(minutes=take)
            label = _LABEL_BY_ACTION.get(action, _DEFAULT_LABEL)
            items.append(StudyPlanItem(new_id(), account_id, day, cursor, end, course, ch, action, label, source, pri, reason, outcome))
            used += take
            remaining -= take
            cursor = end + timedelta(minutes=preferences.buffer_minutes)
            if cursor >= se:
                slot_i += 1
                cursor = slots[slot_i][0] if slot_i < len(slots) else cursor
        if remaining:
            overflow += remaining
    explanation = [f'{used} min planifiées sur {capacity} min disponibles.',
                   f'{len(busy)} indisponibilité(s) respectée(s).',
                   'Priorités: examen, erreurs, répétition espacée, évaluation et pratique.']
    if overflow:
        explanation.append(f'{overflow} min non planifiées: EduNova protège votre limite quotidienne au lieu de surcharger la journée.')
    return DailyPlan(day, tuple(items), used, capacity, overflow, tuple(explanation), now)
