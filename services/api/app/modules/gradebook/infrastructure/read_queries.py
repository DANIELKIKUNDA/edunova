from dataclasses import fields

from sqlalchemy import select

from app.modules.gradebook.application.read_models import GradebookView, GradeComponentView, GradeMarkView
from app.modules.gradebook.infrastructure.sqlalchemy_repo import ComponentRow, GradebookRow, MarkRow


def _view(model, row):
    return model(**{field.name: getattr(row, field.name) for field in fields(model)})


class SqlGradebookReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def of_offering(self, institution_id, offering_id):
        with self.sessions() as s:
            row = s.scalar(select(GradebookRow).where(
                GradebookRow.institution_id == institution_id, GradebookRow.offering_id == offering_id))
            return _view(GradebookView, row) if row else None

    def components(self, institution_id, gradebook_id, kinds):
        with self.sessions() as s:
            rows = s.scalars(select(ComponentRow).where(
                ComponentRow.institution_id == institution_id, ComponentRow.gradebook_id == gradebook_id,
                ComponentRow.kind.in_(kinds))).all()
            return tuple(_view(GradeComponentView, row) for row in rows)

    def marks(self, institution_id, gradebook_id, component_ids, accounts=None):
        criteria = [MarkRow.institution_id == institution_id, MarkRow.gradebook_id == gradebook_id,
                    MarkRow.component_id.in_(component_ids)]
        if accounts is not None:
            criteria.append(MarkRow.student_account_id.in_(accounts))
        with self.sessions() as s:
            return tuple(_view(GradeMarkView, row) for row in s.scalars(select(MarkRow).where(*criteria)).all())
