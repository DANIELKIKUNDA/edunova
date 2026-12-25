from sqlalchemy import select

from app.modules.assignments.application.read_models import AssignmentView, SubmissionView
from app.modules.assignments.infrastructure.sqlalchemy_repo import AssignmentRow, SubmissionRow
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
