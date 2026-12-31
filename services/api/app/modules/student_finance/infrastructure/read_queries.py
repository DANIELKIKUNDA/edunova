from sqlalchemy import case, func, select

from app.modules.student_finance.infrastructure.sqlalchemy_repo import StudentChargeRow


class SqlStudentBalanceReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def balances(self, institution_id, student_id, today):
        """(currency, charged, paid, overdue, next due date), summed by the database."""
        c = StudentChargeRow
        left = c.amount_minor - c.paid_minor
        with self.sessions() as s:
            rows = s.execute(select(
                c.currency, func.sum(c.amount_minor), func.sum(c.paid_minor),
                func.sum(case((c.due_on < today, left), else_=0)),
                func.min(case((left > 0, case((c.due_on >= today, c.due_on))))),
            ).where(c.institution_id == institution_id, c.student_id == student_id, c.state != 'void')
                .group_by(c.currency).order_by(c.currency)).all()
        return tuple((currency, int(charged), int(paid), int(overdue or 0), due) for currency, charged, paid, overdue, due in rows)
