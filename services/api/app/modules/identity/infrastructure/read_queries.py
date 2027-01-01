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


class SqlAccountLogins:
    def __init__(self, sessions):
        self.sessions = sessions

    def logins(self, account_id):
        with self.sessions() as s:
            row = s.execute(select(AccountRow.email, AccountRow.phone_number).where(AccountRow.id == account_id)).first()
            return tuple(login for login in row or () if login)
