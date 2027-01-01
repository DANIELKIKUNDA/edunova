"""Rules of a mobile money checkout that involve more than the payment itself."""
from datetime import timedelta

# Time left to confirm a mobile money prompt.
CHECKOUT_LIFETIME = timedelta(minutes=15)
IDEMPOTENCY_KEY_MIN_LENGTH = 8


def has_usable_idempotency_key(idempotency_key) -> bool:
    return bool(idempotency_key) and len(idempotency_key) >= IDEMPOTENCY_KEY_MIN_LENGTH


def ensure_known_plan(plan):
    if not plan:
        raise ValueError("unknown_plan")


def ensure_supported_provider(provider):
    if not provider:
        raise ValueError("unsupported_payment_provider")


def ensure_phone_number_given(phone_number):
    if not phone_number.strip():
        raise ValueError("phone_number_required")


def ensure_known_payment_reference(payment):
    """A provider event is only applied to a checkout that EduNova started."""
    if not payment:
        raise ValueError("unknown_payment_reference")
