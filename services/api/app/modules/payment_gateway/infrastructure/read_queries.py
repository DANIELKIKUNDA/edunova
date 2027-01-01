from sqlalchemy import and_, func, select

from app.modules.payment_gateway.infrastructure.sqlalchemy_repo import PaymentIntentRow, ReconciliationRecordRow


class SqlOnlinePaymentReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def without_answer(self, institution_id, now):
        """Still pending although the operator should have answered."""
        row = PaymentIntentRow
        with self.sessions() as s:
            return s.scalar(select(func.count()).select_from(row).where(
                row.institution_id == institution_id, row.status == 'pending', row.expires_at <= now))

    def in_disagreement(self, institution_id):
        """Payments whose last check says something else than the operator."""
        check, payment = ReconciliationRecordRow, PaymentIntentRow
        last = select(check.payment_intent_id, func.max(check.checked_at).label('checked_at')).group_by(
            check.payment_intent_id).subquery()
        with self.sessions() as s:
            return s.scalar(select(func.count(check.payment_intent_id.distinct()))
                .join(last, and_(last.c.payment_intent_id == check.payment_intent_id,
                                 last.c.checked_at == check.checked_at))
                .join(payment, payment.id == check.payment_intent_id)
                .where(payment.institution_id == institution_id, check.matched.is_(False)))
