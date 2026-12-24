"""Which devices may receive push notifications."""

PUSH_PLATFORMS = {"android", "ios", "web"}


def ensure_push_registration(platform: str, token: str) -> None:
    if platform not in PUSH_PLATFORMS:
        raise ValueError("unsupported_push_platform")
    if len(token.strip()) < 16:
        raise ValueError("invalid_push_token")
