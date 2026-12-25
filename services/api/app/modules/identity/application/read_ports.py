"""What other contexts may ask about accounts: only whether one is usable."""
from typing import Protocol


class AccountStatusReads(Protocol):
    def account_state(self, transaction, account_id: str) -> str | None: ...
