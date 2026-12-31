from sqlalchemy import and_, func, or_, select

from app.modules.assignments.application.read_models import (
    AssignmentView, CopiesToGradeView, SubmissionView, WorkToHandInView)
from app.modules.assignments.domain.model import OPEN_STATES
from app.modules.assignments.infrastructure.sqlalchemy_repo import (
    AssignmentGroupRow, AssignmentRow, ReopenGrantRow, SubmissionRow)
from app.shared.infrastructure.views import views


class SqlAssignmentReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def released(self, institution_id, offering_ids):
        with self.sessions() as s:
            return views(AssignmentView, s.scalars(select(AssignmentRow).where(
                AssignmentRow.institution_id == institution_id, AssignmentRow.offering_id.in_(offering_ids),
                AssignmentRow.state.in_(['published', 'closed', 'grading', 'results_published']))).all())

    def submitted(self, institution_id, assignment_ids):
        if not assignment_ids:
            return ()
        with self.sessions() as s:
            return views(SubmissionView, s.scalars(select(SubmissionRow).where(
                SubmissionRow.institution_id == institution_id, SubmissionRow.assignment_id.in_(assignment_ids),
                SubmissionRow.state.in_(['submitted', 'late', 'returned', 'graded']))).all())

    def copies_to_grade(self, institution_id, offering_ids):
        """Works with copies nobody marked yet; only the last attempt of a student counts."""
        copy, work = SubmissionRow, AssignmentRow
        last = select(copy.assignment_id, copy.student_account_id, func.max(copy.attempt_no).label('attempt_no')).where(
            copy.institution_id == institution_id, copy.state != 'draft').group_by(
            copy.assignment_id, copy.student_account_id).subquery()
        oldest = func.min(copy.submitted_at)
        with self.sessions() as s:
            return tuple(CopiesToGradeView(*row) for row in s.execute(select(
                work.id, work.offering_id, work.title, func.count(copy.id), oldest)
                .join(copy, copy.assignment_id == work.id)
                .join(last, and_(last.c.assignment_id == copy.assignment_id, last.c.attempt_no == copy.attempt_no,
                                 last.c.student_account_id == copy.student_account_id))
                .where(work.institution_id == institution_id, work.offering_id.in_(offering_ids),
                       work.state.in_(['published', 'closed', 'grading']), copy.state.in_(['submitted', 'late']))
                .group_by(work.id, work.offering_id, work.title).order_by(oldest, work.id)))

    def works_to_hand_in(self, institution_id, offering_ids, account_id, now):
        """Works this student may still hand in and has not: a group's copy counts for its members."""
        work, copy, grant = AssignmentRow, SubmissionRow, ReopenGrantRow
        with self.sessions() as s:
            candidates = s.execute(select(work.id, work.offering_id, work.title, work.due_at,
                                          or_(work.closes_at.is_(None), work.closes_at >= now)).where(
                work.institution_id == institution_id, work.offering_id.in_(offering_ids),
                work.state.in_([state.value for state in OPEN_STATES]),
                or_(work.opens_at.is_(None), work.opens_at <= now)).order_by(work.due_at, work.id)).all()
            ids = [row.id for row in candidates]
            groups = {(g.assignment_id, g.group_key) for g in s.scalars(select(AssignmentGroupRow).where(
                AssignmentGroupRow.assignment_id.in_(ids)))
                if account_id in g.member_account_ids.split('\n')}
            done = {assignment for assignment, student, group in s.execute(select(
                copy.assignment_id, copy.student_account_id, copy.group_key).where(
                copy.assignment_id.in_(ids), copy.state != 'draft').distinct())
                if student == account_id or (assignment, group) in groups}
            reopened = {assignment for assignment, student, group in s.execute(select(
                grant.assignment_id, grant.student_account_id, grant.group_key).where(
                grant.assignment_id.in_(ids), grant.until >= now))
                if student == account_id or (assignment, group) in groups or not (student or group)}
        return tuple(WorkToHandInView(id, offering, title, due_at) for id, offering, title, due_at, open_now in candidates
                     if id not in done and (open_now or id in reopened))
