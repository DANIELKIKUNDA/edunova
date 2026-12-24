"""Decisions of the engagement domain."""


# --- business values held by the domain
from datetime import UTC, datetime, timedelta

from app.modules.engagement.domain.policies import due_assessment_reminders

def test_prepared_learner_skips_the_early_reminder():
    now = datetime(2026, 1, 1, tzinfo=UTC)
    starts = now + timedelta(days=10)
    labels = lambda readiness: [x[0] for x in due_assessment_reminders(starts_at=starts, now=now, readiness=readiness)]
    assert labels(84) == ['j3', 'j1', 'h3']
    assert labels(85) == ['j1', 'h3']
