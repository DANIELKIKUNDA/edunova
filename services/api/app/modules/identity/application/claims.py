"""Accounts opened by an institution, then claimed by the person they belong to.

The code proves that the institution handed the account over. Only its fingerprint is kept.
"""
from __future__ import annotations

import secrets
from hashlib import sha256
from typing import Protocol
from uuid import uuid4

from app.modules.identity.domain.claims import AccountClaim, found
from app.modules.identity.domain.model import Account
from app.modules.identity.domain.policies import (
    ensure_login_is_free, ensure_login_looks_right, ensure_password_is_long_enough, waits_for_owner)
from app.shared.application.ports.unit_of_work import transactional

_LETTERS = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'  # nothing that reads like something else


class ClaimReads(Protocol):
    def by_code(self, code_hash) -> AccountClaim | None: ...


class ClaimStore(ClaimReads, Protocol):
    def by_code_for_update(self, code_hash) -> AccountClaim | None: ...
    def save(self, claim: AccountClaim) -> None: ...


def new_code():
    return ''.join(secrets.choice(_LETTERS) for _ in range(12))


def fingerprint(code):
    return sha256(''.join(c for c in code.upper() if c.isalnum()).encode()).hexdigest()


class AccountClaimQueries:
    def __init__(self, accounts, claims: ClaimReads, now):
        self.accounts = accounts
        self.claims = claims
        self.now = now

    def waits_for_owner(self, account_id):
        return waits_for_owner(self.accounts.get(account_id))

    def preview(self, code):
        """Whose account it is, before choosing a password."""
        claim = found(self.claims.by_code(fingerprint(code)))
        claim.ensure_usable(self.now())
        return claim.opened_by, self.accounts.get(claim.account_id).display_name


class AccountClaimCommands:
    def __init__(self, unit_of_work, accounts, claims: ClaimStore, hasher, now):
        self.unit_of_work = unit_of_work
        self.accounts = accounts
        self.claims = claims
        self.hasher = hasher
        self.now = now

    @transactional
    def open_account(self, display_name):
        account = Account.opened_for(str(uuid4()), display_name, self.now())
        self.accounts.save(account)
        return account.id

    @transactional
    def issue_code(self, account_id, opened_by):
        """None when its owner already uses the account: there is nothing left to hand over."""
        if not waits_for_owner(self.accounts.get(account_id)):
            return None
        code = new_code()
        self.claims.save(AccountClaim.issue(account_id, opened_by, fingerprint(code), self.now()))
        return code

    @transactional
    def accept(self, code, login, password):
        now = self.now()
        used = found(self.claims.by_code_for_update(fingerprint(code))).use(now)
        ensure_login_looks_right(login)
        ensure_password_is_long_enough(password)
        ensure_login_is_free(self.accounts.find_by_login(login))
        account = self.accounts.get(used.account_id).claimed_with(login, self.hasher.hash(password))
        self.accounts.save(account)
        self.claims.save(used)
        return account
