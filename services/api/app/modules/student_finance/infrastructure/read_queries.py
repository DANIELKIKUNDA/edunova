from datetime import timedelta

from sqlalchemy import and_, case, func, select

from app.modules.student_finance.application.read_models import DrawerView, OverdueView, OwnDrawerView
from app.modules.student_finance.infrastructure.sqlalchemy_repo import (
    CashSessionRow, FeeItemRow, FeeScheduleRow, FinanceReceiptRow, StudentChargeRow)
from app.shared.infrastructure.views import views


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


class SqlMoneyDayReads:
    """What the cash office looks at each day, summed by the database."""

    def __init__(self, sessions):
        self.sessions = sessions

    def own_drawer(self, institution_id, cashier_id):
        drawer, receipt = CashSessionRow, FinanceReceiptRow
        with self.sessions() as s:
            row = s.execute(select(drawer.currency, drawer.opened_at, func.count(receipt.id), func.sum(receipt.amount_minor))
                .outerjoin(receipt, and_(receipt.institution_id == drawer.institution_id,
                                         receipt.issued_by == drawer.cashier_id, receipt.payment_method == 'cash',
                                         receipt.reversed.is_(False), receipt.issued_at >= drawer.opened_at))
                .where(drawer.institution_id == institution_id, drawer.cashier_id == cashier_id, drawer.state == 'open')
                .group_by(drawer.id, drawer.currency, drawer.opened_at)).first()
        return OwnDrawerView(row[0], row[1], row[2], int(row[3] or 0)) if row else None

    def open_drawers(self, institution_id):
        return self._drawers(CashSessionRow.opened_at, CashSessionRow.institution_id == institution_id,
                             CashSessionRow.state == 'open')

    def drawers_with_gap(self, institution_id, since):
        return self._drawers(CashSessionRow.closed_at.desc(), CashSessionRow.institution_id == institution_id,
                             CashSessionRow.closed_at >= since, CashSessionRow.variance_minor != 0)

    def _drawers(self, order, *criteria):
        with self.sessions() as s:
            return views(DrawerView, s.scalars(select(CashSessionRow).where(*criteria)
                                               .order_by(order, CashSessionRow.id)))

    def overdue(self, institution_id, today):
        """One line per student and currency: what is late, by days past the due date."""
        c = StudentChargeRow
        left, day = c.amount_minor - c.paid_minor, lambda n: today - timedelta(days=n)
        late = lambda *when: func.sum(case((and_(*when), left), else_=0))
        with self.sessions() as s:
            rows = s.execute(select(
                c.student_id, c.currency, func.min(c.due_on),
                late(c.due_on >= day(30)), late(c.due_on < day(30), c.due_on >= day(60)),
                late(c.due_on < day(60), c.due_on >= day(90)), late(c.due_on < day(90)),
            ).where(c.institution_id == institution_id, c.state != 'void', c.due_on < today, left > 0)
                .group_by(c.student_id, c.currency).order_by(func.min(c.due_on), c.student_id, c.currency)).all()
        return tuple(OverdueView(student, currency, oldest, tuple(int(x) for x in late_by_age))
                     for student, currency, oldest, *late_by_age in rows)

    def fees_of_years(self, institution_id, year_ids):
        """(currency, asked, settled) for the fees of these academic years."""
        c = StudentChargeRow
        with self.sessions() as s:
            rows = s.execute(select(c.currency, func.sum(c.amount_minor), func.sum(c.paid_minor))
                .join(FeeItemRow, FeeItemRow.id == c.fee_item_id)
                .join(FeeScheduleRow, FeeScheduleRow.id == FeeItemRow.schedule_id)
                .where(c.institution_id == institution_id, c.state != 'void',
                       FeeScheduleRow.academic_year_id.in_(year_ids)).group_by(c.currency)).all()
        return tuple((currency, int(asked), int(settled)) for currency, asked, settled in rows)

    def received_between(self, institution_id, start, end):
        """{currency: money received}, cash and mobile, without the receipts cancelled since."""
        r = FinanceReceiptRow
        with self.sessions() as s:
            return {currency: int(total) for currency, total in s.execute(
                select(r.currency, func.sum(r.amount_minor)).where(
                    r.institution_id == institution_id, r.reversed.is_(False),
                    r.issued_at >= start, r.issued_at < end).group_by(r.currency))}

    def published_scopes(self, institution_id):
        """(programme, academic year) for which fees can already be asked."""
        row = FeeScheduleRow
        with self.sessions() as s:
            return frozenset(s.execute(select(row.program_unit_id, row.academic_year_id).where(
                row.institution_id == institution_id, row.state == 'published').distinct()).tuples())

    def draft_schedules(self, institution_id):
        with self.sessions() as s:
            return s.scalar(select(func.count()).select_from(FeeScheduleRow).where(
                FeeScheduleRow.institution_id == institution_id, FeeScheduleRow.state == 'draft'))

    def registrations_with_fees(self, institution_id):
        with self.sessions() as s:
            return frozenset(s.scalars(select(StudentChargeRow.registration_id).where(
                StudentChargeRow.institution_id == institution_id).distinct()))
