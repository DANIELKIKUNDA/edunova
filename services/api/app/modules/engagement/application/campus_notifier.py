"""Notify every student of a course at once (new TP, new course document, results).

Each message becomes a push NotificationIntent for each student. The engagement
service still applies the student's own preferences, and the push dispatcher
worker delivers the intents when they are due.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

from ..domain.model import DeliveryChannel, EngagementCategory, NotificationIntent


class CampusNotifier:
    def __init__(self, engagement, now):
        self.engagement = engagement
        self.now = now

    def notify(self, account_ids, *, title: str, body: str, dedupe_key: str, deep_link: str,
               fire_at: datetime | None = None, priority: int = 90) -> int:
        """Schedule one push per account; returns how many were accepted."""
        now = self.now()
        when = fire_at if fire_at and fire_at > now else now
        accepted = 0
        for account_id in dict.fromkeys(account_ids):
            intent = NotificationIntent(
                id=f"cn_{uuid4().hex}", account_id=account_id, dedupe_key=dedupe_key,
                category=EngagementCategory.SYSTEM, channel=DeliveryChannel.PUSH,
                title=title[:120], body=body[:400], deep_link=deep_link,
                fire_at=when, expires_at=when + timedelta(days=7), priority=priority,
            )
            try:
                if self.engagement.schedule(intent):
                    accepted += 1
            except Exception:
                # A notification problem must never undo the teacher's action.
                continue
        return accepted
