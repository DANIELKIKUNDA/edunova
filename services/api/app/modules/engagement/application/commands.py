"""Write side of engagement: each command is one transaction."""
from __future__ import annotations
from datetime import UTC, datetime, timedelta
from .ports import EngagementRepository, PushRegistry, PushSender
from ..domain.model import (
    DeliveryChannel, EngagementDay, NotificationIntent,
    NotificationPreferences, StreakSummary, next_allowed_utc,
)
from app.modules.engagement.application.queries import EngagementQueries
from app.shared.application.ports.unit_of_work import transactional


class EngagementCommands:
    def __init__(self, queries: EngagementQueries, unit_of_work, repository: EngagementRepository, push_registry: PushRegistry, now=lambda: datetime.now(UTC), push_sender: PushSender | None=None):
        self.queries = queries
        self.unit_of_work = unit_of_work
        self.repository = repository
        self.push_registry = push_registry
        self.now = now
        self.push_sender = push_sender
    @transactional
    def update_preferences(self, account_id: str, preferences: NotificationPreferences) -> NotificationPreferences:
        self.repository.save_preferences(account_id, preferences)
        return preferences
    @transactional
    def register_push(self, account_id: str, device_id: str, platform: str, token: str) -> None:
        if platform not in {"android", "ios", "web"}:
            raise ValueError("unsupported_push_platform")
        if len(token.strip()) < 16:
            raise ValueError("invalid_push_token")
        self.push_registry.register(account_id, device_id, platform, token.strip())
    @transactional
    def revoke_push(self, account_id: str, device_id: str) -> None:
        self.push_registry.revoke(account_id, device_id)
    @transactional
    def schedule(self, intent: NotificationIntent) -> bool:
        prefs = self.queries.preferences(intent.account_id)
        if not prefs.category_enabled(intent.category):
            return False
        if intent.channel == DeliveryChannel.PUSH and not prefs.push_enabled:
            return False
        adjusted = NotificationIntent(
            id=intent.id, account_id=intent.account_id, dedupe_key=intent.dedupe_key,
            category=intent.category, channel=intent.channel, title=intent.title, body=intent.body,
            deep_link=intent.deep_link, fire_at=next_allowed_utc(intent.fire_at, prefs),
            expires_at=max(intent.expires_at, next_allowed_utc(intent.fire_at, prefs) + timedelta(hours=1)),
            priority=intent.priority, created_at=intent.created_at,
        )
        day_key = adjusted.fire_at.date().isoformat()
        existing = self.repository.list_scheduled_for_day(intent.account_id, day_key)
        if any(x.dedupe_key == adjusted.dedupe_key for x in existing):
            return False
        if prefs.max_daily_notifications == 0:
            return False
        if len(existing) >= prefs.max_daily_notifications:
            lowest = min(existing, key=lambda x: x.priority, default=None)
            if lowest is None or adjusted.priority <= lowest.priority:
                return False
            self.repository.cancel_intent(lowest.id)
        return self.repository.save_intent(adjusted)
    def dispatch_due_push(self, limit: int = 100) -> dict[str, int]:
        if self.push_sender is None:
            return {"sent": 0, "invalid_tokens": 0, "skipped": 0}
        sent = invalid_count = skipped = 0
        now = self.now()
        for intent in self.repository.list_due_push(now, limit):
            prefs = self.queries.preferences(intent.account_id)
            if not prefs.push_enabled or not prefs.category_enabled(intent.category) or intent.expires_at <= now:
                skipped += 1
                self.repository.mark_delivered(intent.id, now)
                continue
            tokens = self.push_registry.active_tokens(intent.account_id)
            if not tokens:
                skipped += 1
                self.repository.mark_delivered(intent.id, now)
                continue
            invalid = self.push_sender.send(tokens=tokens, title=intent.title, body=intent.body, deep_link=intent.deep_link)
            for token in invalid:
                self.push_registry.revoke_token(token)
            invalid_count += len(invalid)
            sent += 1
            self.repository.mark_delivered(intent.id, now)
        return {"sent": sent, "invalid_tokens": invalid_count, "skipped": skipped}
    @transactional
    def record_activity(self, account_id: str, day: EngagementDay) -> StreakSummary:
        self.repository.upsert_day(account_id, day)
        return self.queries.streak(account_id)
