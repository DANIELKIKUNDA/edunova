from sqlalchemy import select, update

from app.modules.student_records.application.contracts import CourseRegistrationState, StudentCourseRegistration
from app.modules.student_records.infrastructure.sqlalchemy_repo import StudentCourseRegistrationRow


class SqlCourseRegistrationAdapter:
    def __init__(self, sf):
        self.sf = sf

    def course_registration(self, student_id, curriculum_course_id):
        with self.sf() as s:
            r=s.scalar(select(StudentCourseRegistrationRow).where(StudentCourseRegistrationRow.student_id==student_id,StudentCourseRegistrationRow.curriculum_course_id==curriculum_course_id))
            if not r:return None
            return StudentCourseRegistration(r.id,r.registration_id,r.student_id,r.curriculum_course_id,r.semester,r.course_code,r.course_title,float(r.credits) if r.credits is not None else None,CourseRegistrationState(r.state),r.created_at)
    def set_course_registration_state(self, registration_id, state):
        with self.sf() as s:
            result=s.execute(update(StudentCourseRegistrationRow).where(StudentCourseRegistrationRow.id==registration_id).values(state=state.value))
            if result.rowcount!=1:
                s.rollback();return False
            s.commit()
            return True
