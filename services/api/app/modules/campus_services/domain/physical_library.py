"""Physical library circulation. Separate from the EduNova digital learning library."""
from dataclasses import dataclass
from datetime import datetime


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
    loan_days: int = 21
    max_open_loans: int = 3
    max_renewals: int = 2
    renewal_days: int = 14
    row_version: int = 0  # 0 = effective default, no custom policy row
    updated_at: datetime | None = None
