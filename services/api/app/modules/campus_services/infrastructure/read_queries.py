from sqlalchemy import func, select

from app.modules.campus_services.infrastructure.physical_library_repo import PhysicalLoanRow as Loan


class SqlLateLoanReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def late_loans(self, institution_id, account_id, now):
        with self.sessions() as s:
            return s.scalar(select(func.count()).select_from(Loan).where(
                Loan.institution_id == institution_id, Loan.borrower_account_id == account_id,
                Loan.returned_at.is_(None), Loan.due_at < now))
