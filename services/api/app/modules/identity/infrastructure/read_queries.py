from sqlalchemy import select

from app.modules.identity.infrastructure.sqlalchemy_repo import AccountRow


class SqlAccountStatusReads:
    def account_state(self, transaction, account_id):
        row = transaction.get(AccountRow, account_id)
        return row.state if row is not None else None


class SqlAccountNames:
    def __init__(self, sessions):
        self.sessions = sessions

    def names(self, account_ids):
        with self.sessions() as s:
            return dict(s.execute(select(AccountRow.id, AccountRow.display_name).where(
                AccountRow.id.in_(account_ids))).tuples().all())
