from sqlalchemy import and_, func, or_, select

from app.modules.student_records.application.read_models import (
    CourseLineView, RegistrationView, StudentEventView, StudentFileView)
from app.modules.student_records.domain.model import RegistrationState, StudentState
from app.modules.student_records.infrastructure.sqlalchemy_repo import (
    AcademicRegistrationRow, StudentCourseRegistrationRow, StudentEventRow, StudentRecordRow)
from app.shared.infrastructure.views import chunks, view, views


def _contains(column, word):
    escaped = word.lower().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    return func.lower(column).like(f'%{escaped}%', escape='\\')


class SqlStudentFileReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def _one(self, *criteria):
        with self.sessions() as s:
            return view(StudentFileView, s.scalar(select(StudentRecordRow).where(*criteria)))

    def file(self, institution_id, student_id):
        return self._one(StudentRecordRow.institution_id == institution_id, StudentRecordRow.id == student_id)

    def file_of_account(self, institution_id, account_id):
        return self._one(StudentRecordRow.institution_id == institution_id, StudentRecordRow.account_id == account_id)

    def search(self, institution_id, text, limit, units=None):
        """Every word must match a name, the matricule or the phone number."""
        fields = (StudentRecordRow.given_names, StudentRecordRow.family_name,
                  StudentRecordRow.matricule, StudentRecordRow.phone_number)
        words = [or_(*(_contains(field, word) for field in fields)) for word in text.split()]
        if units is not None:
            words.append(StudentRecordRow.program_unit_id.in_(units))
        with self.sessions() as s:
            return views(StudentFileView, s.scalars(select(StudentRecordRow).where(
                StudentRecordRow.institution_id == institution_id, *words).order_by(
                StudentRecordRow.family_name, StudentRecordRow.given_names, StudentRecordRow.id).limit(limit)))

    def registrations(self, institution_id, student_id):
        with self.sessions() as s:
            return views(RegistrationView, s.scalars(select(AcademicRegistrationRow).where(
                AcademicRegistrationRow.institution_id == institution_id,
                AcademicRegistrationRow.student_id == student_id).order_by(
                AcademicRegistrationRow.registered_at.desc(), AcademicRegistrationRow.id)))

    def courses(self, student_id):
        row = StudentCourseRegistrationRow
        with self.sessions() as s:
            return tuple(CourseLineView(r.id, r.curriculum_course_id, r.registration_id, r.course_code, r.course_title, r.semester,
                                        float(r.credits) if r.credits is not None else None, r.state)
                         for r in s.scalars(select(row).where(row.student_id == student_id).order_by(
                             row.semester, row.course_title, row.id)))

    def recent_events(self, student_id, limit):
        with self.sessions() as s:
            return views(StudentEventView, s.scalars(select(StudentEventRow).where(
                StudentEventRow.student_id == student_id).order_by(
                StudentEventRow.created_at.desc(), StudentEventRow.id).limit(limit)))

    def files(self, institution_id, student_ids):
        found = {}
        with self.sessions() as s:
            for part in chunks(sorted(student_ids)):
                found.update((r.id, view(StudentFileView, r)) for r in s.scalars(select(StudentRecordRow).where(
                    StudentRecordRow.institution_id == institution_id, StudentRecordRow.id.in_(part))))
        return found

    def registration_counts(self, institution_id, year_ids, units=None):
        """(cohort, active students, of whom registered for one of these years)."""
        student, registration = StudentRecordRow, AcademicRegistrationRow
        wanted = [student.institution_id == institution_id, student.state == StudentState.ACTIVE.value]
        if units is not None:
            wanted.append(student.program_unit_id.in_(units))
        registered = and_(registration.student_id == student.id, registration.academic_year_id.in_(year_ids),
                          registration.state == RegistrationState.ENROLLED.value)
        with self.sessions() as s:
            return tuple(s.execute(select(
                student.cohort_id, func.count(student.id.distinct()), func.count(registration.student_id.distinct()))
                .outerjoin(registration, registered).where(*wanted).group_by(student.cohort_id)).tuples().all())

    def enrolled(self, institution_id, year_ids):
        """(registration, programme, academic year) of the students registered for these years."""
        student, registration = StudentRecordRow, AcademicRegistrationRow
        with self.sessions() as s:
            return tuple(s.execute(select(registration.id, student.program_unit_id, registration.academic_year_id)
                .join(student, student.id == registration.student_id)
                .where(registration.institution_id == institution_id, registration.academic_year_id.in_(year_ids),
                       registration.state == RegistrationState.ENROLLED.value)).tuples().all())

    def students_registered(self, institution_id, year_id):
        """How many students followed that year, finished since or not."""
        registration = AcademicRegistrationRow
        with self.sessions() as s:
            return s.scalar(select(func.count(registration.student_id.distinct())).where(
                registration.institution_id == institution_id, registration.academic_year_id == year_id,
                registration.state.in_([RegistrationState.ENROLLED.value, RegistrationState.COMPLETED.value])))
