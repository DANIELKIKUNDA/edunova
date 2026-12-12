from __future__ import annotations


PRODUCTION_LIKE_ENVS = frozenset({"production", "staging", "preproduction"})
PILOT_ENVS = frozenset({"staging", "preproduction"})


def normalize_environment(value: str) -> str:
    return value.strip().lower()


def is_production_like_env(value: str) -> bool:
    return normalize_environment(value) in PRODUCTION_LIKE_ENVS


def sandbox_payments_enabled(environment: str, provider: str) -> bool:
    env = normalize_environment(environment)
    mode = provider.strip().lower()
    if env in {"development", "test"}:
        return True
    return env in PILOT_ENVS and mode == "sandbox"


DEV_ONLY_GATEWAY_SANDBOX_SECRET = "edunova-sandbox-secret"
MIN_GATEWAY_SANDBOX_SECRET_LENGTH = 32


def payment_gateway_sandbox_secret(environment: str, provider: str, configured_secret: str | None) -> str | None:
    """Return the HMAC secret for the student-fee sandbox provider, or None when it must stay off.

    The sandbox callback can settle student fees, so it follows the same boundary as
    commerce sandbox payments: always available in development/test, only on explicit
    opt-in in staging/preproduction with a strong secret, and never in production.
    """
    env = normalize_environment(environment)
    secret = (configured_secret or "").strip()
    if env in {"development", "test"}:
        return secret or DEV_ONLY_GATEWAY_SANDBOX_SECRET
    if not sandbox_payments_enabled(env, provider):
        return None
    if len(secret) < MIN_GATEWAY_SANDBOX_SECRET_LENGTH or secret == DEV_ONLY_GATEWAY_SANDBOX_SECRET:
        raise RuntimeError(
            f"PAYMENT_SANDBOX_SECRET must contain at least {MIN_GATEWAY_SANDBOX_SECRET_LENGTH} characters when sandbox payments are enabled"
        )
    return secret
