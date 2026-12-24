from __future__ import annotations

from dataclasses import dataclass

from app.modules.identity.application.ports import AccountRepository, TokenIssuer
from app.modules.identity.domain.policies import ensure_access_token_claims, ensure_account_usable


@dataclass(frozen=True)
class AuthContext:
    account_id: str


class Authenticator:
    def __init__(self, *, accounts: AccountRepository, tokens: TokenIssuer) -> None:
        self.accounts = accounts
        self.tokens = tokens

    def authenticate(self, token: str) -> AuthContext:
        payload = self.tokens.decode_access(token)
        ensure_access_token_claims(payload)
        account = self.accounts.get(str(payload["sub"]))
        ensure_account_usable(account)
        account.ensure_token_is_current(int(payload.get("ver", 0)))
        return AuthContext(account_id=account.id)
