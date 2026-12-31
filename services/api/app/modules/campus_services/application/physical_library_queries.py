"""Read side of campus_services: never writes."""
from datetime import timedelta
from uuid import uuid4
from app.modules.access_control.application.contracts import Permission as P, may
from app.modules.campus_services.application.ports import CampusAccess
from app.modules.campus_services.domain.policies import is_read_only
from app.modules.campus_services.domain.physical_library import PhysicalBook, PhysicalCopy, PhysicalLoan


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
    def admin(self, account, institution, permission):
        member = self.member(account, institution)
        if not may(member, permission):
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
        borrower = None if may(member, P.LIBRARY_LOANS_ALL) else account
        return self.repo.loans(institution, borrower=borrower)
    def eligible_renewal_ids(self, account, institution):
        member = self.member(account, institution)
        if is_read_only(member.role):
            return frozenset()
        return self.repo.eligible_renewal_ids(institution, account, self.now())
