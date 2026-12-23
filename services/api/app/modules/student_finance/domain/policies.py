from datetime import date

from app.modules.student_finance.domain.model import ChargeState, TxKind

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


def allocate_oldest_first(charges, amount_minor, currency):
    """Spreads a credit over the unpaid charges, earliest due date first."""
    unpaid = sorted(
        (c for c in charges if c.currency == currency
         and c.state in {ChargeState.OPEN, ChargeState.PARTIAL} and c.amount_minor > c.paid_minor),
        key=lambda c: (c.due_on is None, c.due_on or date.max, c.created_at, c.id),
    )
    if amount_minor > sum(c.amount_minor - c.paid_minor for c in unpaid):
        raise ValueError("finance_credit_exceeds_balance")
    allocations, remaining = [], amount_minor
    for charge in unpaid:
        if remaining <= 0:
            break
        part = min(remaining, charge.amount_minor - charge.paid_minor)
        allocations.append((charge, part))
        remaining -= part
    return allocations
