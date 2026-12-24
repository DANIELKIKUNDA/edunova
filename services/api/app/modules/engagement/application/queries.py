"""Read side of engagement: never writes."""
from __future__ import annotations
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from .ports import EngagementRepository, PushRegistry, PushSender
from ..domain.model import (
    DeliveryChannel, EngagementCategory, NotificationIntent,
    NotificationPreferences, StreakSummary,
)


class EngagementQueries:
    def __init__(self, repository: EngagementRepository, push_registry: PushRegistry, now=lambda: datetime.now(UTC), push_sender: PushSender | None = None):
        self.repository = repository
        self.push_registry = push_registry
        self.now = now
        self.push_sender = push_sender
    def preferences(self, account_id: str) -> NotificationPreferences:
        return self.repository.get_preferences(account_id)
    def assessment_reminders(self, *, account_id: str, event_id: str, course_title: str, starts_at: datetime, readiness: int) -> tuple[NotificationIntent, ...]:
        now = self.now()
        result = []
        for label, delta, priority in (("j3", timedelta(days=3), 72), ("j1", timedelta(days=1), 86), ("h3", timedelta(hours=3), 96)):
            fire_at = starts_at - delta
            if fire_at <= now or fire_at >= starts_at:
                continue
            if label == "j3" and readiness >= 85:
                continue
            body = f"Préparation actuelle : {readiness} %. Continue avec la prochaine action utile."
            result.append(NotificationIntent(
                id=str(uuid4()), account_id=account_id, dedupe_key=f"assessment:{event_id}:{label}",
                category=EngagementCategory.ASSESSMENT, channel=DeliveryChannel.LOCAL,
                title=f"{course_title} — évaluation bientôt", body=body,
                deep_link=f"/calendar?event={event_id}", fire_at=fire_at,
                expires_at=starts_at, priority=priority,
            ))
        return tuple(result)
    def streak(self, account_id: str) -> StreakSummary:
        days = sorted(self.repository.recent_days(account_id, 120), key=lambda x: x.day_key)
        active = [d for d in days if d.active]
        if not active:
            return StreakSummary(0, 0, None, 0, 0)
        best = current_run = 1
        previous = datetime.fromisoformat(active[0].day_key).date()
        for d in active[1:]:
            current = datetime.fromisoformat(d.day_key).date()
            if current == previous + timedelta(days=1):
                current_run += 1
            elif current != previous:
                best = max(best, current_run)
                current_run = 1
            previous = current
        best = max(best, current_run)
        today = self.now().date()
        active_dates = {datetime.fromisoformat(d.day_key).date() for d in active}
        current = 0
        cursor = today if today in active_dates else today - timedelta(days=1)
        while cursor in active_dates:
            current += 1
            cursor -= timedelta(days=1)
        rolling_start = today - timedelta(days=6)
        weekly = [d for d in active if datetime.fromisoformat(d.day_key).date() >= rolling_start]
        return StreakSummary(current, best, active[-1].day_key, len(weekly), sum(d.active_minutes for d in weekly))
