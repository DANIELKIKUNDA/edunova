"""The members of an institution with the names people know them by."""
from __future__ import annotations

from typing import Protocol


class AccountNames(Protocol):
    def names(self, account_ids) -> dict[str, str]: ...


class MemberDirectoryQueries:
    def __init__(self, campus, accounts: AccountNames):
        self.campus = campus
        self.accounts = accounts

    def members(self, actor_id, institution_id):
        """Same reach as the member list: a dean only names the people of the faculty."""
        members = self.campus.list_members(actor_id, institution_id)
        names = self.accounts.names({m.account_id for m in members})
        return tuple((m, names.get(m.account_id)) for m in members)
