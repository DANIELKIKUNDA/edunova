"""Test helper: a medical curriculum has 131 courses, and a jury only judges complete files."""
from sqlalchemy import update

from app.modules.student_records.infrastructure.sqlalchemy_repo import StudentCourseRegistrationRow as Row
from app.runtime import runtime


def exempt(student_id, *but):
    """Exempts the student from every course except these ones, whose marks are still expected."""
    with runtime.sessions() as s:
        s.execute(update(Row).where(Row.student_id == student_id, Row.curriculum_course_id.not_in(but)).values(state='exempted'))
        s.commit()
