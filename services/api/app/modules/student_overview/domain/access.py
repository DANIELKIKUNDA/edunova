"""Who sees which part of a student's file. One table, so it can be read and discussed."""
from enum import StrEnum


class Section(StrEnum):
    IDENTITY = 'identity'
    CONTACTS = 'contacts'
    ACADEMICS = 'academics'
    ATTENDANCE = 'attendance'
    FINANCE = 'finance'  # amounts
    FINANCE_STATUS = 'finance_status'  # up to date or not, never the amounts
    REQUESTS = 'requests'
    DOCUMENTS = 'documents'
    HISTORY = 'history'


_GOVERNANCE = frozenset(Section)
_MONEY = frozenset({Section.IDENTITY, Section.CONTACTS, Section.FINANCE, Section.FINANCE_STATUS})

SECTIONS_BY_ROLE = {
    'owner': _GOVERNANCE,
    'rector': _GOVERNANCE,
    'admin': _GOVERNANCE,
    'academic_admin': _GOVERNANCE,
    # The registrar follows the whole file, but amounts belong to the finance staff.
    'registrar': _GOVERNANCE - {Section.FINANCE},
    'finance_officer': _MONEY,
    'cashier': _MONEY - {Section.CONTACTS},
}


def readable_sections(role, *, own_file):
    """A student reads all of their own file and nothing of anyone else's."""
    if own_file and role == 'student':
        return _GOVERNANCE
    return SECTIONS_BY_ROLE.get(role, frozenset())


def ensure_readable(role, *, own_file=False):
    sections = readable_sections(role, own_file=own_file)
    if not sections:
        raise PermissionError('student_overview_forbidden')
    return sections
