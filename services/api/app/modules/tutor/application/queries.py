"""Read side of tutor: never writes. A learner only reads their own sessions."""


class TutorQueries:
    def __init__(self, repo):
        self.repo = repo

    def session(self, account_id, session_id):
        return self.repo.session(account_id, session_id)

    def turns(self, account_id, session_id):
        return self.repo.turns(account_id, session_id)
