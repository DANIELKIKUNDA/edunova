"""Physical library circulation. Separate from the EduNova digital learning library."""
from dataclasses import dataclass
from datetime import datetime, timedelta

# Default circulation policy, effective while a tenant has no custom policy row.
LOAN_DAYS = 21
MAX_OPEN_LOANS = 3
MAX_RENEWALS = 2
RENEWAL_DAYS = 14


@dataclass(frozen=True, slots=True)
class PhysicalBook:
    id: str
    institution_id: str
    title: str
    author: str
    isbn: str
    created_at: datetime

    @classmethod
    def catalogue(cls, id, institution_id, *, title, author, isbn, now):
        title, author, isbn = title.strip(), author.strip(), isbn.strip()
        if not (1 <= len(title) <= 240 and 1 <= len(author) <= 180 and len(isbn) <= 32):
            raise ValueError('campus_library_book_invalid')
        return cls(id, institution_id, title, author, isbn, now)


@dataclass(frozen=True, slots=True)
class PhysicalCopy:
    id: str
    institution_id: str
    book_id: str
    barcode: str
    active: bool
    created_at: datetime
    condition: str = 'serviceable'  # serviceable, damaged, lost, withdrawn
    row_version: int = 1

    @classmethod
    def accession(cls, id, institution_id, *, book_id, barcode, now):
        barcode = barcode.strip().upper()
        if not 1 <= len(barcode) <= 64:
            raise ValueError('campus_library_barcode_invalid')
        return cls(id, institution_id, book_id, barcode, True, now)


@dataclass(frozen=True, slots=True)
class PhysicalLoan:
    id: str
    institution_id: str
    copy_id: str
    borrower_account_id: str
    borrowed_at: datetime
    due_at: datetime
    returned_at: datetime | None
    row_version: int
    renewal_count: int = 0
    last_renewed_at: datetime | None = None
    closure_reason: str | None = None  # returned, damaged, lost; NULL = open


@dataclass(frozen=True, slots=True)
class PhysicalLibraryPolicy:
    institution_id: str
    loan_days: int = LOAN_DAYS
    max_open_loans: int = MAX_OPEN_LOANS
    max_renewals: int = MAX_RENEWALS
    renewal_days: int = RENEWAL_DAYS
    row_version: int = 0  # 0 = effective default, no custom policy row
    updated_at: datetime | None = None

    def ensure_borrow_quota_left(self, open_loans: int) -> None:
        if open_loans >= self.max_open_loans:
            raise ValueError('campus_library_borrower_quota_exceeded')

    def due_date(self, borrowed_at: datetime) -> datetime:
        return borrowed_at + timedelta(days=self.loan_days)

    def ensure_loan_renewable(self, due_at: datetime, renewal_count: int, now: datetime) -> None:
        if due_at <= now:
            raise ValueError('campus_library_loan_overdue_no_renewal')
        if renewal_count >= self.max_renewals:
            raise ValueError('campus_library_renewal_limit_reached')

    def renewed_due_date(self, due_at: datetime) -> datetime:
        return due_at + timedelta(days=self.renewal_days)

    def renewable_loan_ids(self, open_loans, now: datetime) -> frozenset[str]:
        """One overdue loan blocks the renewal of all the borrower's loans."""
        if any(loan.due_at <= now for loan in open_loans):
            return frozenset()
        return frozenset(loan.id for loan in open_loans if loan.renewal_count < self.max_renewals)


def ensure_no_overdue_loan_blocks_borrowing(has_overdue_loan: bool) -> None:
    if has_overdue_loan:
        raise ValueError('campus_library_overdue_loans_block_borrow')


def ensure_no_overdue_loan_blocks_renewal(has_other_overdue_loan: bool) -> None:
    if has_other_overdue_loan:
        raise ValueError('campus_library_overdue_loans_block_renewal')


def ensure_copy_can_circulate(copy: PhysicalCopy | None) -> None:
    if copy is None or not copy.active or copy.condition != 'serviceable':
        raise ValueError('campus_library_copy_unavailable')


def ensure_copy_restorable(copy: PhysicalCopy) -> None:
    """Only a quarantined DAMAGED copy can return to inventory."""
    if copy.condition != 'damaged' or copy.active:
        raise ValueError('campus_library_copy_not_restorable')
