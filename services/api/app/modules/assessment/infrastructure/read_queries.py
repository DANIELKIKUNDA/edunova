from dataclasses import fields

from sqlalchemy import select

from app.modules.assessment.application.read_models import AttemptView, BlueprintView, QuestionView, ResultView
from app.modules.assessment.infrastructure.sqlalchemy_repo import AttemptRow, BlueprintRow, QuestionRow, ResultRow


class SqlAssessmentReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def question(self, question_id):
        return next(iter(self.questions([question_id])), None)

    def questions(self, question_ids, course_id=None):
        criteria = [QuestionRow.id.in_(question_ids)]
        if course_id is not None:
            criteria.append(QuestionRow.course_id == course_id)
        return self._many(QuestionView, QuestionRow, question_ids, criteria)

    def blueprint(self, blueprint_id):
        return next(iter(self._many(BlueprintView, BlueprintRow, [blueprint_id],
                                    [BlueprintRow.id == blueprint_id])), None)

    def blueprints(self, blueprint_ids, course_id):
        return self._many(BlueprintView, BlueprintRow, blueprint_ids,
                          [BlueprintRow.id.in_(blueprint_ids), BlueprintRow.course_id == course_id])

    def graded_attempts(self, blueprint_ids, accounts=None):
        if accounts is not None and not accounts:
            return ()
        criteria = [AttemptRow.blueprint_id.in_(blueprint_ids), AttemptRow.state == 'graded']
        if accounts is not None:
            criteria.append(AttemptRow.account_id.in_(accounts))
        return self._many(AttemptView, AttemptRow, blueprint_ids, criteria)

    def attempts(self, attempt_ids):
        return self._many(AttemptView, AttemptRow, attempt_ids, [AttemptRow.id.in_(attempt_ids)])

    def results_of_attempts(self, attempt_ids):
        return self._many(ResultView, ResultRow, attempt_ids, [ResultRow.attempt_id.in_(attempt_ids)])

    def blueprints_of_courses(self, course_ids):
        return self._many(BlueprintView, BlueprintRow, course_ids, [BlueprintRow.course_id.in_(course_ids)])

    def attempts_in_state(self, blueprint_ids, state):
        return self._many(AttemptView, AttemptRow, blueprint_ids,
                          [AttemptRow.blueprint_id.in_(blueprint_ids), AttemptRow.state == state])

    def _many(self, model, row_class, keys, criteria):
        if not keys:
            return ()
        with self.sessions() as s:
            rows = s.scalars(select(row_class).where(*criteria)).all()
            return tuple(model(**{f.name: getattr(row, f.name) for f in fields(model)}) for row in rows)
