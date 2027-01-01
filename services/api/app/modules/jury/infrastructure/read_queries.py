from collections import defaultdict

from sqlalchemy import select

from app.modules.jury.application.read_models import JuryInProgressView
from app.modules.jury.domain.policies import complete_files, is_carried, next_step
from app.modules.jury.infrastructure.sqlalchemy_repo import (
    JuryMemberRow, JuryMinutesRow, JuryOutcomeRow, JurySessionRow, JuryVoteRow)


class SqlJuryProgressReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def in_progress(self, institution_id, account_id):
        """Every session not published yet, and how many files wait for this member's vote."""
        with self.sessions() as s:
            sessions = s.scalars(select(JurySessionRow).where(
                JurySessionRow.institution_id == institution_id, JurySessionRow.state != 'published')
                .order_by(JurySessionRow.created_at, JurySessionRow.id)).all()
            ids = [x.id for x in sessions]
            grouped = lambda row: self._by_session(s.scalars(select(row).where(row.session_id.in_(ids))))
            members, files, votes, minutes = (grouped(row) for row in (
                JuryMemberRow, JuryOutcomeRow, JuryVoteRow, JuryMinutesRow))
            return tuple(self._view(x, members[x.id], files[x.id], votes[x.id], minutes[x.id], account_id)
                         for x in sessions)

    @staticmethod
    def _by_session(rows):
        found = defaultdict(list)
        for row in rows:
            found[row.session_id].append(row)
        return found

    @staticmethod
    def _view(session, members, files, votes, minutes, account_id):
        voting = {m.account_id: m.role for m in members if m.voting}
        cast = defaultdict(list)
        for vote in votes:
            if vote.account_id in voting:
                cast[vote.student_id].append(vote)
        complete = complete_files(files)
        undecided = [f for f in complete if not is_carried(cast[f.student_id], session.quorum)]
        mine = [f for f in complete if account_id in voting and session.state == 'draft'
                and account_id not in {v.account_id for v in cast[f.student_id]}]
        return JuryInProgressView(
            session.id, session.cohort_id, session.name,
            next_step(session.state, session.quorum, len(voting), 'president' in voting.values(),
                      len(files), len(undecided), bool(minutes), len(files) - len(complete)),
            len(files), len(undecided), len(mine), len(files) - len(complete))
