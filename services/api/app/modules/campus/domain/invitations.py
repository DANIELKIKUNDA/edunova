"""An invitation is addressed to an e-mail or a phone number, before any account exists."""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from app.modules.campus.domain.model import CampusRole, ensure_current, is_active_membership

LIFETIME = timedelta(days=14)
MAX_PER_REQUEST = 200
_EMAIL = re.compile(r'[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+')
# A number typed the local way (0970…) belongs to the country of the institution.
_CALLING_CODES = {'CD': '243', 'CG': '242', 'RW': '250', 'BI': '257', 'ZM': '260', 'TZ': '255', 'UG': '256', 'KE': '254',
                  'AO': '244', 'CM': '237', 'GA': '241', 'FR': '33', 'BE': '32'}


class InvitationState(StrEnum):
    PENDING = 'pending'
    ACCEPTED = 'accepted'
    CANCELLED = 'cancelled'


def normal_contact(value: str, country_code: str) -> str:
    """One spelling per person: lower-case e-mail, or international phone number."""
    text = value.strip()
    if '@' in text:
        if len(text) > 254 or not _EMAIL.fullmatch(text):
            raise ValueError('campus_invitation_invalid_contact')
        return text.lower()
    digits = re.sub(r'[\s().\-]', '', text)
    if digits.startswith('00'):
        digits = '+' + digits[2:]
    elif digits.startswith('0') and country_code in _CALLING_CODES:
        digits = f'+{_CALLING_CODES[country_code]}{digits[1:]}'
    if not re.fullmatch(r'\+[1-9]\d{7,14}', digits):
        raise ValueError('campus_invitation_invalid_contact')
    return digits


def addressees(contacts, country_code) -> tuple[str, ...]:
    people = tuple(dict.fromkeys(normal_contact(c, country_code) for c in contacts))
    if not 1 <= len(people) <= MAX_PER_REQUEST:
        raise ValueError('campus_invitation_invalid_count')
    return people


def closed():
    return ValueError('campus_invitation_closed')


def found(invitation):
    if not invitation:
        raise ValueError('campus_invitation_not_found')
    return invitation


def masked(contact: str) -> str:
    """Enough for the right person to recognise it, not enough to copy it."""
    if '@' in contact:
        name, domain = contact.split('@', 1)
        return f'{name[0]}…@{domain}'
    return f'{contact[:4]}…{contact[-2:]}'


@dataclass(frozen=True, slots=True)
class Invitation:
    id: str
    institution_id: str
    contact: str
    role: CampusRole
    unit_id: str | None
    code_hash: str
    state: InvitationState
    expires_at: datetime
    invited_by: str
    accepted_by: str | None
    row_version: int
    created_at: datetime
    updated_at: datetime

    @staticmethod
    def send(id, institution_id, contact, role, unit_id, code_hash, actor_id, now):
        return Invitation(id, institution_id, contact, role, unit_id, code_hash, InvitationState.PENDING,
                          now + LIFETIME, actor_id, None, 1, now, now)

    def _next(self, now, **changes):
        return replace(self, row_version=self.row_version + 1, updated_at=now, **changes)

    def _ensure_pending(self):
        if self.state != InvitationState.PENDING:
            raise closed()

    def expired(self, now):
        return now >= self.expires_at

    def send_again(self, role, unit_id, code_hash, actor_id, now):
        """A new code replaces the old one, which stops working."""
        self._ensure_pending()
        return self._next(now, role=role, unit_id=unit_id, code_hash=code_hash, invited_by=actor_id,
                          expires_at=now + LIFETIME)

    def cancel(self, expected_version, now):
        ensure_current(self.row_version, expected_version)
        self._ensure_pending()
        return self._next(now, state=InvitationState.CANCELLED)

    def ensure_usable(self, now):
        self._ensure_pending()
        if self.expired(now):
            raise ValueError('campus_invitation_expired')

    def is_for(self, logins, country_code):
        for login in logins:
            try:
                if normal_contact(login, country_code) == self.contact:
                    return True
            except ValueError:
                continue
        return False

    def ensure_may_join(self, logins, country_code, existing, now):
        """The code alone is not enough: it was sent to one person."""
        self.ensure_usable(now)
        if not self.is_for(logins, country_code):
            raise ValueError('campus_invitation_for_someone_else')
        if existing and is_active_membership(existing.state):
            raise ValueError('campus_member_already_active')
        if existing and not existing.is_pending_invitation and existing.updated_at > self.updated_at:
            raise closed()  # suspended or removed since

    def accept(self, account_id, now):
        return self._next(now, state=InvitationState.ACCEPTED, accepted_by=account_id)
