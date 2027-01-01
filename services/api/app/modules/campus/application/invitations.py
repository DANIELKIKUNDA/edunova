"""Inviting people who may not have an account yet.

No message leaves from here: the code is returned once to the person who invites, who shares it
the way they already talk to the other. Only its fingerprint is kept.
"""
from __future__ import annotations

import secrets
from hashlib import sha256
from typing import Protocol
from uuid import uuid4

from app.modules.access_control.application.contracts import Permission as P
from app.modules.campus.domain.invitations import Invitation, addressees, found, masked
from app.modules.campus.domain.model import Membership, MembershipState
from app.shared.application.ports.unit_of_work import transactional

_LETTERS = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'  # nothing that reads like something else


class AccountLogins(Protocol):
    def logins(self, account_id) -> tuple[str, ...]: ...


class InvitationReads(Protocol):
    def pending(self, institution_id) -> tuple[Invitation, ...]: ...
    def by_code(self, code_hash) -> Invitation | None: ...


class InvitationStore(InvitationReads, Protocol):
    def get(self, institution_id, invitation_id) -> Invitation | None: ...
    def pending_for(self, institution_id, contact) -> Invitation | None: ...
    def save(self, invitation, expected_version=None) -> None: ...


def new_code():
    return ''.join(secrets.choice(_LETTERS) for _ in range(12))


def fingerprint(code):
    return sha256(''.join(c for c in code.upper() if c.isalnum()).encode()).hexdigest()


class InvitationQueries:
    def __init__(self, campus, repo, invitations: InvitationReads, accounts: AccountLogins, now):
        self.campus = campus
        self.repo = repo
        self.invitations = invitations
        self.accounts = accounts
        self.now = now

    def pending(self, actor_id, institution_id):
        actor = self.campus.holder(actor_id, institution_id, P.MEMBERS_INVITE)
        units, now = self.campus.rights(actor).units_for(P.MEMBERS_INVITE), self.now()
        return tuple((x, x.expired(now)) for x in self.invitations.pending(institution_id)
                     if units is None or x.unit_id in units)

    def preview(self, account_id, code):
        """What someone holding the code may know before joining."""
        invitation = found(self.invitations.by_code(fingerprint(code)))
        invitation.ensure_usable(self.now())
        institution = self.repo.institution(invitation.institution_id)
        mine = invitation.is_for(self.accounts.logins(account_id), institution.country_code)
        return institution, invitation, masked(invitation.contact), mine


class InvitationCommands:
    def __init__(self, campus, unit_of_work, repo, invitations: InvitationStore, accounts: AccountLogins, now, audit=None):
        self.campus = campus
        self.unit_of_work = unit_of_work
        self.repo = repo
        self.invitations = invitations
        self.accounts = accounts
        self.now = now
        self.audit = audit

    def _audit(self, actor_id, action, invitation):
        if self.audit:
            self.audit.write(actor_id=actor_id, action=action, entity_type='campus_invitation', entity_id=invitation.id,
                             metadata={'institution_id': invitation.institution_id, 'role': invitation.role.value})

    def _ensure_may_invite(self, actor_id, institution_id, role, unit_id):
        actor = self.campus.allowed(actor_id, institution_id, P.MEMBERS_INVITE, unit_id)
        self.campus.assert_can_assign_role(actor, role)
        Membership.ensure_role_is_scoped(role, unit_id)
        if unit_id and not self.repo.unit(institution_id, unit_id):
            raise ValueError('campus_unit_not_found')
        return actor

    @transactional
    def invite(self, actor_id, institution_id, *, contacts, role, unit_id=None):
        """Everyone or no one. Inviting again someone who waits sends a new code."""
        institution = self.campus.ensure_writable(institution_id)
        self._ensure_may_invite(actor_id, institution_id, role, unit_id)
        people = addressees(contacts, institution.country_code)
        sent, now = [], self.now()
        for contact in people:
            waiting, code = self.invitations.pending_for(institution_id, contact), new_code()
            if waiting:
                self._ensure_may_invite(actor_id, institution_id, waiting.role, waiting.unit_id)
                invitation = waiting.send_again(role, unit_id, fingerprint(code), actor_id, now)
            else:
                invitation = Invitation.send(uuid4().hex, institution_id, contact, role, unit_id, fingerprint(code),
                                             actor_id, now)
            self.invitations.save(invitation, waiting.row_version if waiting else None)
            self._audit(actor_id, 'campus.invitation.sent', invitation)
            sent.append((invitation, code))
        return tuple(sent)

    @transactional
    def cancel(self, actor_id, institution_id, invitation_id, expected_version):
        self.campus.ensure_writable(institution_id)
        self.campus.holder(actor_id, institution_id, P.MEMBERS_INVITE)
        old = found(self.invitations.get(institution_id, invitation_id))
        self._ensure_may_invite(actor_id, institution_id, old.role, old.unit_id)
        invitation = old.cancel(expected_version, self.now())
        self.invitations.save(invitation, old.row_version)
        self._audit(actor_id, 'campus.invitation.cancelled', invitation)
        return invitation

    @transactional
    def accept(self, account_id, code):
        """Joins at once: whoever accepts has already said yes."""
        old, now = found(self.invitations.by_code(fingerprint(code))), self.now()
        institution = self.campus.ensure_writable(old.institution_id)
        existing = self.repo.membership(institution.id, account_id)
        old.ensure_may_join(self.accounts.logins(account_id), institution.country_code, existing, now)
        try:  # the person who invited may have left, or lost this right, since
            actor = self._ensure_may_invite(old.invited_by, institution.id, old.role, old.unit_id)
            if existing:
                self.campus.assert_can_manage(actor, existing.role)
        except PermissionError as error:
            raise ValueError('campus_invitation_closed') from error
        member = Membership(
            existing.id if existing else uuid4().hex, institution.id, account_id, old.role, MembershipState.ACTIVE,
            old.unit_id, old.invited_by, now, existing.row_version + 1 if existing else 1,
            existing.created_at if existing else now, now)
        invitation = old.accept(account_id, now)
        self.invitations.save(invitation, old.row_version)
        self.repo.save_membership(member, existing.row_version if existing else None)
        self._audit(account_id, 'campus.invitation.accepted', invitation)
        return institution, member
