"""A pilot invitation works once, before it expires."""
from dataclasses import replace


def consumed_invitation(invitation, now):
    """Returns the used invitation; `now` is asked only for an unused one."""
    if not invitation or invitation.used or invitation.expires_at <= now():
        raise ValueError('invalid_or_expired_invitation')
    return replace(invitation, used=True)
