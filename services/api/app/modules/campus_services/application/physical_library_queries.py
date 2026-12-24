"""Read side of campus_services: never writes."""
from datetime import timedelta
from uuid import uuid4
from app.modules.campus.application.contracts import MemberRole
from app.modules.campus_services.application.ports import CampusAccess
from app.modules.campus_services.domain.physical_library import PhysicalBook, PhysicalCopy, PhysicalLoan

_ADMINS = frozenset({MemberRole.OWNER, MemberRole.RECTOR, MemberRole.ADMIN, MemberRole.ACADEMIC_ADMIN})
_READ_ALL = _ADMINS | {MemberRole.AUDITOR}
# Fixed v1.0 library circulation policy. Tenant-customisable policies remain future work.
LOAN_DAYS = 21
MAX_OPEN_LOANS = 3
MAX_RENEWALS = 2
RENEWAL_DAYS = 14


class PhysicalLibraryQueries:
    def __init__(self, repo, campus: CampusAccess, now, audit=None):
        self.repo, self.campus, self.now, self.audit = repo, campus, now, audit
    def member(self, account, institution):
        member = self.campus.active_member(institution, account)
        if member is None:
            raise PermissionError('campus_library_active_membership_required')
        if not self.campus.is_institution_active(institution):
            raise PermissionError('campus_library_institution_not_active')
        return member
    def admin(self, account, institution):
        member = self.member(account, institution)
        if member.role not in _ADMINS:
            raise PermissionError('campus_library_admin_required')
        return member
    def policy(self, account, institution):
        self.member(account, institution)
        return self.repo.policy(institution)
    def books(self, account, institution):
        self.member(account, institution)
        return self.repo.books(institution)
    def copies(self, account, institution, *, book_id=None):
        self.member(account, institution)
        return self.repo.copies(institution, book_id=book_id)
    def available_copy_ids(self, account, institution):
        self.member(account, institution)
        return self.repo.available_copy_ids(institution)
    def loans(self, account, institution):
        member = self.member(account, institution)
        borrower = None if member.role in _READ_ALL else account
        return self.repo.loans(institution, borrower=borrower)
    def eligible_renewal_ids(self, account, institution):
        member = self.member(account, institution)
        if member.role == MemberRole.AUDITOR:
            return frozenset()
        return self.repo.eligible_renewal_ids(institution, account, self.now())
