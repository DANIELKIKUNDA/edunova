"""What course delivery may read and change in a student's course registrations."""
from typing import Protocol

from app.modules.student_records.application.contracts import CourseRegistrationState, StudentCourseRegistration


class CourseRegistrationPort(Protocol):
    def course_registration(self, student_id: str, curriculum_course_id: str) -> StudentCourseRegistration | None: ...

    def set_course_registration_state(self, registration_id: str, state: CourseRegistrationState) -> bool: ...
