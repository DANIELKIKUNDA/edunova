from app.modules.identity.infrastructure.sqlalchemy_repo import AccountRow


class SqlAccountStatusReads:
    def account_state(self, transaction, account_id):
        row = transaction.get(AccountRow, account_id)
        return row.state if row is not None else None
