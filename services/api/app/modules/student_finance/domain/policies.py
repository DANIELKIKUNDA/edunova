from datetime import date

from app.modules.student_finance.domain.model import ChargeState, PaymentPlanLine, SponsorState, TxKind

DEBITS = {TxKind.CHARGE, TxKind.REFUND}
CREDITS = {TxKind.PAYMENT, TxKind.SCHOLARSHIP, TxKind.DISCOUNT, TxKind.SPONSOR, TxKind.REVERSAL}


def totals_by_currency(ledger):
    """(debits, credits, balances), each keyed by currency."""
    debits, credits, balances = {}, {}, {}
    for currency in sorted({x.currency for x in ledger}):
        debits[currency] = sum(x.amount_minor for x in ledger if x.currency == currency and x.kind in DEBITS)
        credits[currency] = sum(x.amount_minor for x in ledger if x.currency == currency and x.kind in CREDITS)
        balances[currency] = debits[currency] - credits[currency]
    return debits, credits, balances


def _unpaid_by_due_date(charges, currency):
    """Financial due date decides which installment is settled first, never the identifier."""
    return sorted(
        (c for c in charges if c.currency == currency
         and c.state in {ChargeState.OPEN, ChargeState.PARTIAL} and c.amount_minor > c.paid_minor),
        key=lambda c: (c.due_on is None, c.due_on or date.max, c.created_at, c.id),
    )


def _spread(charges, amount_minor):
    """(allocations, what could not be placed)."""
    allocations, remaining = [], amount_minor
    for charge in charges:
        if remaining <= 0:
            break
        part = min(remaining, charge.amount_minor - charge.paid_minor)
        allocations.append((charge, part))
        remaining -= part
    return allocations, remaining


def allocate_oldest_first(charges, amount_minor, currency):
    """Spreads a credit over the unpaid charges, earliest due date first."""
    unpaid = _unpaid_by_due_date(charges, currency)
    if amount_minor > sum(c.amount_minor - c.paid_minor for c in unpaid):
        raise ValueError("finance_credit_exceeds_balance")
    return _spread(unpaid, amount_minor)[0]


def allocate_payment_by_due_date(charges, amount_minor, currency):
    """Spreads a posted payment, earliest due date first; every unit must find a charge."""
    unpaid = _unpaid_by_due_date(charges, currency)
    if not unpaid:
        raise ValueError("finance_no_open_charges")
    if amount_minor > sum(c.amount_minor - c.paid_minor for c in unpaid):
        raise ValueError("finance_overpayment_requires_explicit_credit_policy")
    allocations, remaining = _spread(unpaid, amount_minor)
    if remaining:
        raise ValueError("finance_allocation_incomplete")
    return allocations


CREDIT_KINDS = {TxKind.SCHOLARSHIP, TxKind.DISCOUNT, TxKind.SPONSOR}


def ensure_assessable(schedule, institution_id):
    if not schedule or schedule.institution_id != institution_id or schedule.state != 'published':
        raise ValueError("finance_published_schedule_required")


def ensure_registration_matches_schedule(student, schedule, registration, registration_id):
    if (student.program_unit_id != schedule.program_unit_id or not registration
            or registration.id != registration_id):
        raise ValueError("finance_registration_schedule_mismatch")


def ensure_payment_amount(amount_minor):
    if amount_minor <= 0:
        raise ValueError("finance_invalid_payment_amount")


def ensure_cash_can_be_taken(cash_session, currency):
    """Cash is received inside the cashier's open session, in its currency."""
    if not cash_session or cash_session.currency != currency:
        raise ValueError("finance_cash_session_required")


def ensure_external_reference_replay(receipt, student_id, amount_minor, currency, method):
    """An external provider reference must never acknowledge a different payment."""
    if receipt.reversed:
        raise ValueError("finance_external_reference_reversed")
    if (receipt.student_id, receipt.amount_minor, receipt.currency, receipt.payment_method) != (
            student_id, amount_minor, currency, method):
        raise ValueError("finance_external_reference_conflict")


def allocate_payment(charges, amount_minor, currency):
    """Spreads a payment over the open charges, in ledger order; no overpayment."""
    open_charges = [c for c in charges if c.currency == currency
                    and c.state in {ChargeState.OPEN, ChargeState.PARTIAL}]
    if not open_charges:
        raise ValueError("finance_no_open_charges")
    outstanding = sum(c.amount_minor - c.paid_minor for c in open_charges)
    if amount_minor > outstanding:
        raise ValueError("finance_overpayment_requires_explicit_credit_policy")
    return _spread(open_charges, amount_minor)[0]


def ensure_credit_request(kind, amount_minor, note):
    if kind not in CREDIT_KINDS or amount_minor <= 0 or not note or not note.strip():
        raise ValueError("finance_invalid_credit")


def ensure_within_balance(amount_minor, balance_minor):
    if amount_minor > balance_minor:
        raise ValueError("finance_credit_exceeds_balance")


def ensure_reference_unused(ledger, reference, kind):
    if any(x.reference == reference and x.kind == kind for x in ledger):
        raise ValueError("finance_credit_reference_used")


def ensure_no_open_cash_session(cash_session):
    if cash_session:
        raise ValueError("finance_cash_session_already_open")


def ensure_cash_session_open(cash_session):
    if not cash_session:
        raise ValueError("finance_cash_session_not_open")


def ensure_sponsor_usable(agreement, institution_id, today):
    if not agreement or agreement.institution_id != institution_id or agreement.state != SponsorState.ACTIVE:
        raise ValueError("finance_sponsor_not_active")
    if today < agreement.valid_from or today > agreement.valid_until:
        raise ValueError("finance_sponsor_outside_validity")


def ensure_payment_plan_request(existing_plan, reason, lines):
    if existing_plan:
        raise ValueError("finance_payment_plan_exists")
    if not reason or not reason.strip() or not lines:
        raise ValueError("finance_payment_plan_invalid")


def payment_plan_currency(charges):
    currencies = {c.currency for c in charges if c.state != ChargeState.VOID and c.paid_minor < c.amount_minor}
    if len(currencies) != 1:
        raise ValueError("finance_payment_plan_currency_ambiguous")
    return next(iter(currencies))


def schedule_installments(lines, charges, new_id):
    """Installments are numbered once, dated in order and add up to what is still owed."""
    outstanding = sum(c.amount_minor - c.paid_minor for c in charges if c.state != ChargeState.VOID)
    normalized, seen, total, last = [], set(), 0, None
    for number, amount, due in lines:
        if number < 1 or number in seen or amount <= 0 or (last and due < last):
            raise ValueError("finance_payment_plan_invalid")
        seen.add(number)
        last = due
        total += amount
        normalized.append(PaymentPlanLine(new_id(), '', number, amount, due))
    if total != outstanding:
        raise ValueError("finance_payment_plan_total_mismatch")
    return normalized


FINANCE_WRITE_ROLES = frozenset({'owner', 'rector', 'admin', 'finance_officer'})
CASH_WRITE_ROLES = FINANCE_WRITE_ROLES | {'cashier'}
# Academic administrators and auditors consult the accounts without changing them.
FINANCE_READ_ROLES = CASH_WRITE_ROLES | {'academic_admin', 'auditor'}

# (bucket, last day overdue it covers); anything older falls in the last bucket.
AGING_LIMITS = (('current', 0), ('1_30', 30), ('31_60', 60), ('61_90', 90))
OLDEST_AGING_BUCKET = '90_plus'


def aged_balances(charges, today):
    """What is still owed, by days past the due date; a charge without due date is current."""
    buckets = {name: 0 for name, _ in AGING_LIMITS}
    buckets[OLDEST_AGING_BUCKET] = 0
    for charge in charges:
        remaining = charge.amount_minor - charge.paid_minor
        if remaining <= 0 or getattr(charge, 'state', None) == 'void':
            continue
        days = (today - charge.due_on).days if charge.due_on else 0
        bucket = next((name for name, limit in AGING_LIMITS if days <= limit), OLDEST_AGING_BUCKET)
        buckets[bucket] += remaining
    return buckets


def ensure_manual_payment_method(method, external_reference):
    if method != 'cash':
        raise ValueError('finance_provider_confirmation_required')
    if not external_reference or not external_reference.strip():
        raise ValueError('finance_cash_reference_required')


def may_read_own_finance(account_id, student):
    return account_id == student.account_id


def is_cashier_role(role):
    return role == 'cashier'


def ensure_cash_refund_allowed(receipt, actor, session):
    if receipt.payment_method != 'cash':
        raise ValueError('finance_provider_refund_confirmation_required')
    if receipt.issued_by != actor or not session or session.currency != receipt.currency:
        raise ValueError('finance_cash_refund_session_required')
    if receipt.issued_at < session.opened_at:
        raise ValueError('finance_cash_refund_session_required')


def aging_by_currency(charges, today):
    return {currency: aged_balances(tuple(c for c in charges if c.currency == currency), today)
            for currency in sorted({c.currency for c in charges})}


def recovery_by_student(charges, today):
    result = {}
    for charge in charges:
        if charge.state == ChargeState.VOID or charge.amount_minor <= charge.paid_minor:
            continue
        student = result.setdefault(charge.student_id, {})
        currency = student.setdefault(charge.currency, {"remaining_minor":0,"overdue_minor":0})
        outstanding = charge.amount_minor - charge.paid_minor
        currency["remaining_minor"] += outstanding
        if charge.due_on and charge.due_on < today:
            currency["overdue_minor"] += outstanding
    return result


def reject_concurrent_cash_open():
    raise ValueError("finance_cash_session_already_open")
