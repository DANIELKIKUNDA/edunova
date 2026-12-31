"""Which part of a student's file each permission opens."""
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


def readable_sections(permissions, *, own_file):
    """A student reads all of their own file; staff read what their functions allow."""
    if own_file:
        return frozenset(Section)
    if 'student.open' not in permissions:
        return frozenset()
    return frozenset(s for s in Section if s == Section.IDENTITY or f'student.{s}' in permissions)


def ensure_readable(sections):
    if not sections:
        raise PermissionError('student_overview_forbidden')
    return sections


def ensure_may_search(units):
    """`units` is None without any limit, and empty when no student may be read."""
    if units is not None and not units:
        raise PermissionError('student_overview_forbidden')
