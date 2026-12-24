"""Write side of campus_services: each command is one transaction."""
from app.shared.application.ports.unit_of_work import transactional
"""Phase 16: circulation d'ouvrages physiques, RBAC et séparation des tenants."""
from datetime import timedelta
from uuid import uuid4
from app.modules.campus.application.contracts import MemberRole
from app.modules.campus_services.application.ports import CampusAccess
from app.modules.campus_services.domain.physical_library import PhysicalBook, PhysicalCopy, PhysicalLoan
from app.modules.campus_services.domain.policies import (ensure_library_item_version, ensure_library_policy_version,
    ensure_library_policy_within_bounds, ensure_loan_incident_condition)

_ADMINS = frozenset({MemberRole.OWNER, MemberRole.RECTOR, MemberRole.ADMIN, MemberRole.ACADEMIC_ADMIN})
_READ_ALL = _ADMINS | {MemberRole.AUDITOR}
# Fixed v1.0 library circulation policy. Tenant-customisable policies remain future work.
LOAN_DAYS = 21
MAX_OPEN_LOANS = 3
MAX_RENEWALS = 2
RENEWAL_DAYS = 14


class PhysicalLibraryCommands:
    def __init__(self, queries, unit_of_work, repo, campus: CampusAccess, now, audit=None):
        self.queries = queries
        self.unit_of_work = unit_of_work
        self.repo, self.campus, self.now, self.audit = repo, campus, now, audit
    def _audit(self, account, action, target, identifier):
        if self.audit:
            self.audit.write(actor_id=account, action=action,
                             entity_type=target, entity_id=identifier, metadata={})
    @transactional
    def update_policy(self, account, institution, *, expected_version, loan_days,
                      max_open_loans, max_renewals, renewal_days):
        self.queries.admin(account, institution)
        ensure_library_policy_within_bounds(loan_days, max_open_loans, max_renewals, renewal_days)
        ensure_library_policy_version(expected_version)
        result = self.repo.update_policy(institution, expected_version=expected_version,
            loan_days=loan_days, max_open_loans=max_open_loans,
            max_renewals=max_renewals, renewal_days=renewal_days, now=self.now())
        self._audit(account, 'campus.library.policy.updated', 'campus_library_policy', institution)
        return result
    @transactional
    def add_book(self, account, institution, *, title, author, isbn=''):
        self.queries.admin(account, institution)
        book = PhysicalBook.catalogue('libb_' + uuid4().hex, institution, title=title,
                                      author=author, isbn=isbn, now=self.now())
        self.repo.add_book(book)
        self._audit(account, 'campus.library.book.created', 'campus_library_book', book.id)
        return book
    @transactional
    def add_copy(self, account, institution, *, book_id, barcode):
        self.queries.admin(account, institution)
        copy = PhysicalCopy.accession('libc_' + uuid4().hex, institution, book_id=book_id,
                                      barcode=barcode, now=self.now())
        self.repo.add_copy(copy)
        self._audit(account, 'campus.library.copy.created', 'campus_library_copy', copy.id)
        return copy
    @transactional
    def borrow(self, account, institution, *, copy_id):
        member = self.queries.member(account, institution)
        if member.role == MemberRole.AUDITOR:
            raise PermissionError('campus_library_auditor_read_only')
        now = self.now()
        loan = PhysicalLoan('libl_' + uuid4().hex, institution, copy_id, account,
                            now, now + timedelta(days=LOAN_DAYS), None, 1)
        # Borrower caps and overdue-block checks happen in the SAME DB transaction
        # as the loan insertion. The repository serializes borrower changes on PG.
        loan = self.repo.borrow(loan, now)
        self._audit(account, 'campus.library.loan.created', 'campus_library_loan', loan.id)
        return loan
    @transactional
    def renew_loan(self, account, institution, *, loan_id, expected_version):
        member = self.queries.member(account, institution)
        if member.role == MemberRole.AUDITOR:
            raise PermissionError('campus_library_auditor_read_only')
        ensure_library_item_version(expected_version)
        # Only the actual borrower can prolong their own loan. Repository checks
        # the borrower and the tenant in the same query, before mutating data.
        result = self.repo.renew_loan(institution, loan_id, account,
                                      expected_version, self.now())
        self._audit(account, 'campus.library.loan.renewed', 'campus_library_loan', loan_id)
        return result
    @transactional
    def return_loan(self, account, institution, *, loan_id, expected_version):
        # A borrower cannot self-certify physical restitution.
        # Check-in is an inventory mutation requiring authorised library staff.
        self.queries.admin(account, institution)
        current = self.repo.loan(institution, loan_id)
        if current is None:
            raise ValueError('campus_library_loan_not_found')
        ensure_library_item_version(expected_version)
        result = self.repo.return_loan(institution, loan_id, expected_version, self.now())
        self._audit(account, 'campus.library.loan.returned', 'campus_library_loan', loan_id)
        return result
    @transactional
    def report_loan_incident(self, account, institution, *, loan_id, expected_version, condition):
        """A staff-confirmed loss/damage closes the loan and quarantines its copy."""
        self.queries.admin(account, institution)
        ensure_loan_incident_condition(condition)
        ensure_library_item_version(expected_version)
        result = self.repo.close_loan_with_incident(
            institution, loan_id, expected_version, condition, self.now())
        self._audit(account, 'campus.library.loan.' + condition,
                    'campus_library_loan', loan_id)
        return result
    @transactional
    def restore_damaged_copy(self, account, institution, *, copy_id, expected_version):
        self.queries.admin(account, institution)
        ensure_library_item_version(expected_version)
        result = self.repo.restore_damaged_copy(institution, copy_id, expected_version)
        self._audit(account, 'campus.library.copy.restored', 'campus_library_copy', copy_id)
        return result
