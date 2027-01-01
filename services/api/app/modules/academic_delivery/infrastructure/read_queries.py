from dataclasses import fields

from sqlalchemy import select

from app.modules.academic_delivery.application.read_models import OfferingCurriculumLinkView, PublishedResultView
from app.modules.academic_delivery.domain.model import latest_attempts
from app.modules.academic_delivery.infrastructure.sqlalchemy_repo import (
    OfferingCurriculumLinkRow, PublishedCourseResultRow)


def _view(model, row):
    return model(**{field.name: getattr(row, field.name) for field in fields(model)})


class SqlAcademicDeliveryReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def offering_link(self, institution_id, offering_id):
        with self.sessions() as s:
            row = s.scalar(select(OfferingCurriculumLinkRow).where(
                OfferingCurriculumLinkRow.institution_id == institution_id,
                OfferingCurriculumLinkRow.offering_id == offering_id))
            return _view(OfferingCurriculumLinkView, row) if row else None

    def results_of_student(self, institution_id, student_id):
        return self._results(PublishedCourseResultRow.institution_id == institution_id,
                             PublishedCourseResultRow.student_id == student_id)

    def attempts_of_student(self, institution_id, student_id):
        """Every attempt, for whoever must say what was known at a given sitting."""
        return self._rows(PublishedCourseResultRow.institution_id == institution_id,
                          PublishedCourseResultRow.student_id == student_id)

    def results_since(self, institution_id, student_id, since):
        return self._results(PublishedCourseResultRow.institution_id == institution_id,
                             PublishedCourseResultRow.student_id == student_id,
                             PublishedCourseResultRow.published_at >= since)

    def results_of_offering(self, institution_id, offering_id, curriculum_course_id, accounts=None):
        if accounts is not None and not accounts:
            return ()
        criteria = [PublishedCourseResultRow.institution_id == institution_id,
                    PublishedCourseResultRow.offering_id == offering_id,
                    PublishedCourseResultRow.curriculum_course_id == curriculum_course_id]
        if accounts is not None:
            criteria.append(PublishedCourseResultRow.student_account_id.in_(accounts))
        return self._results(*criteria)

    def _results(self, *criteria):
        return latest_attempts(self._rows(*criteria))

    def _rows(self, *criteria):
        with self.sessions() as s:
            rows = s.scalars(select(PublishedCourseResultRow).where(*criteria)).all()
            return tuple(_view(PublishedResultView, row) for row in rows)
