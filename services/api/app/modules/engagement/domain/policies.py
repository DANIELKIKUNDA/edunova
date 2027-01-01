"""Which devices may receive push notifications, and when an assessment is recalled."""
from datetime import timedelta

PUSH_PLATFORMS = {"android", "ios", "web"}


def ensure_push_registration(platform: str, token: str) -> None:
    if platform not in PUSH_PLATFORMS:
        raise ValueError("unsupported_push_platform")
    if len(token.strip()) < 16:
        raise ValueError("invalid_push_token")

# (label, lead time before the assessment, priority)
ASSESSMENT_REMINDERS = (
    ("j3", timedelta(days=3), 72), ("j1", timedelta(days=1), 86), ("h3", timedelta(hours=3), 96))
# A well prepared learner is spared the early reminder.
EARLY_REMINDER = "j3"
EARLY_REMINDER_READINESS_CEILING = 85


def due_assessment_reminders(*, starts_at, now, readiness: int):
    """(label, fire_at, priority) of the reminders still worth sending."""
    for label, delta, priority in ASSESSMENT_REMINDERS:
        fire_at = starts_at - delta
        if fire_at <= now or fire_at >= starts_at:
            continue
        if label == EARLY_REMINDER and readiness >= EARLY_REMINDER_READINESS_CEILING:
            continue
        yield label, fire_at, priority
