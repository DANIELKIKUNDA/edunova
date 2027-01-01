from dataclasses import fields

from sqlalchemy import func, select

from app.modules.gradebook.application.read_models import (
    ExamAheadView, GradebookView, GradeComponentView, GradeMarkView)
from app.modules.gradebook.infrastructure.sqlalchemy_repo import (
    ComponentRow, ExamSessionRow, GradebookRow, MarkRow)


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

    def of_offerings(self, institution_id, offering_ids):
        with self.sessions() as s:
            rows = s.scalars(select(GradebookRow).where(
                GradebookRow.institution_id == institution_id, GradebookRow.offering_id.in_(offering_ids))).all()
            return tuple(_view(GradebookView, row) for row in rows)

    def components_of(self, gradebook_id, institution_id=None):
        criteria = [ComponentRow.gradebook_id == gradebook_id]
        if institution_id is not None:
            criteria.append(ComponentRow.institution_id == institution_id)
        with self.sessions() as s:
            return tuple(_view(GradeComponentView, row)
                         for row in s.scalars(select(ComponentRow).where(*criteria)).all())

    def validated_marks(self, gradebook_id, institution_id=None):
        criteria = [MarkRow.gradebook_id == gradebook_id, MarkRow.state == 'validated']
        if institution_id is not None:
            criteria.append(MarkRow.institution_id == institution_id)
        with self.sessions() as s:
            return tuple(_view(GradeMarkView, row) for row in s.scalars(select(MarkRow).where(*criteria)).all())

    def marked_students(self, institution_id, offering_ids):
        """(course, component, title, student) for each mark of a book still open to entry."""
        with self.sessions() as s:
            return tuple(s.execute(select(
                GradebookRow.offering_id, ComponentRow.id, ComponentRow.title, MarkRow.student_account_id)
                .join(ComponentRow, ComponentRow.gradebook_id == GradebookRow.id)
                .join(MarkRow, MarkRow.component_id == ComponentRow.id)
                .where(GradebookRow.institution_id == institution_id, GradebookRow.offering_id.in_(offering_ids),
                       GradebookRow.state == 'open', MarkRow.state != 'void')).tuples().all())

    def exams_between(self, institution_id, offering_ids, now, until):
        exam = ExamSessionRow
        with self.sessions() as s:
            return tuple(ExamAheadView(*row) for row in s.execute(select(
                exam.id, GradebookRow.offering_id, ComponentRow.title, exam.starts_at, exam.ends_at, exam.room)
                .join(GradebookRow, GradebookRow.id == exam.gradebook_id)
                .join(ComponentRow, ComponentRow.id == exam.component_id)
                .where(exam.institution_id == institution_id, GradebookRow.offering_id.in_(offering_ids),
                       exam.state == 'scheduled', exam.ends_at > now, exam.starts_at < until)
                .order_by(exam.starts_at, exam.id)))

    def exams_without_results(self, institution_id, offering_ids, now):
        """{course: when its last exam ended}, while its marks are still not published."""
        exam = ExamSessionRow
        with self.sessions() as s:
            return dict(s.execute(select(GradebookRow.offering_id, func.max(exam.ends_at))
                .join(GradebookRow, GradebookRow.id == exam.gradebook_id)
                .where(exam.institution_id == institution_id, GradebookRow.offering_id.in_(offering_ids),
                       GradebookRow.state.in_(['draft', 'open', 'locked']),
                       exam.state.in_(['scheduled', 'closed']), exam.ends_at <= now)
                .group_by(GradebookRow.offering_id)).tuples().all())
