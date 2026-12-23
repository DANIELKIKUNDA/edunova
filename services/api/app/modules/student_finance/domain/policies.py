from app.modules.student_finance.domain.model import TxKind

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
