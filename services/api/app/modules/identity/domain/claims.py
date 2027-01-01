"""An institution opens an account for someone, who then takes possession of it with a code."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta

LIFETIME = timedelta(days=30)


def found(claim):
    if not claim:
        raise ValueError('account_claim_not_found')
    return claim


@dataclass(frozen=True, slots=True)
class AccountClaim:
    """One per account: a new code replaces the previous one, which stops working."""
    account_id: str
    opened_by: str  # the name its owner will recognise: their institution
    code_hash: str
    expires_at: datetime
    used_at: datetime | None
    created_at: datetime

    @staticmethod
    def issue(account_id, opened_by, code_hash, now):
        return AccountClaim(account_id, opened_by, code_hash, now + LIFETIME, None, now)

    def ensure_usable(self, now):
        if self.used_at:
            raise ValueError('account_claim_closed')
        if now >= self.expires_at:
            raise ValueError('account_claim_expired')

    def use(self, now):
        self.ensure_usable(now)
        return replace(self, used_at=now)
