"""Independent authorization and persistence checks for university pedagogy."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.modules.campus.domain.model import CampusRole, UnitKind
from app.runtime import runtime
from test_student_records_phase5 import admitted_student
from test_university_lot2_security import member


@pytest.fixture
def teaching_fixture():
    owner, inst, application, _, cohort, student = admitted_student('lot3-' + uuid4().hex)
    course = runtime.academic_catalog_repo.courses(student.curriculum_id)[0]
    faculty = runtime.campus_repo.unit(inst.id, student.program_unit_id).parent_id
    sibling = runtime.campus_commands.add_unit(owner, inst.id, kind=UnitKind.FACULTY,
                                               name='Faculté fictive extérieure', code='OTHER')
    own_admin = member(owner, inst, CampusRole.FACULTY_ADMIN, faculty)
    other_admin = member(owner, inst, CampusRole.FACULTY_ADMIN, sibling.id)
    teacher = member(owner, inst, CampusRole.TEACHER, student.program_unit_id)
    other_teacher = member(owner, inst, CampusRole.TEACHER, sibling.id)
    auditor = member(owner, inst, CampusRole.AUDITOR)
    t = runtime.teaching_commands
    catalog = t.create_course(owner, inst.id, code=course.code, title=course.title)
    off = t.create_offering(owner, inst.id, course_id=catalog.id, cohort_id=cohort.id,
                            academic_period_id=cohort.academic_period_id, label='Cours fictif')
    t.assign_teacher(owner, inst.id, off.id, teacher_account_id=teacher)
    return owner, inst, application, cohort, course, off, teacher, other_teacher, own_admin, other_admin, auditor


def test_other_faculty_cannot_bind_canonical_course(teaching_fixture):
    owner, inst, _, _, course, off, _, _, own_admin, other_admin, _ = teaching_fixture
    d = runtime.academic_delivery_commands
    with pytest.raises(PermissionError):
        d.bind_offering(other_admin, inst.id, off.id, course.id)
    assert runtime.academic_delivery_repo.link_for_offering(inst.id, off.id) is None
    assert d.bind_offering(own_admin, inst.id, off.id, course.id).curriculum_course_id == course.id


def test_other_faculty_cannot_approve_syllabus(teaching_fixture):
    owner, inst, _, _, _, off, teacher, _, own_admin, other_admin, _ = teaching_fixture
    t = runtime.teaching_commands
    draft = t.create_syllabus(teacher, inst.id, off.id, title='Plan fictif')
    t.add_syllabus_topic(teacher, inst.id, draft.id, title='Chapitre de recette')
    with pytest.raises(PermissionError):
        t.approve_syllabus(other_admin, inst.id, draft.id, draft.row_version)
    assert runtime.teaching_repo.syllabus(inst.id, draft.id).state.value == 'draft'
    assert t.approve_syllabus(own_admin, inst.id, draft.id, draft.row_version).is_approved


def test_absence_reasons_are_not_visible_to_unassigned_teacher_or_auditor(teaching_fixture):
    owner, inst, application, _, course, off, teacher, other_teacher, _, _, auditor = teaching_fixture
    t = runtime.teaching_commands
    runtime.academic_delivery_commands.bind_offering(owner, inst.id, off.id, course.id)
    t.publish_offering(teacher, inst.id, off.id, off.row_version)
    now = datetime.now(UTC)
    lesson = t.add_session(teacher, inst.id, off.id, title='Cours de recette',
                           starts_at=now, ends_at=now+timedelta(hours=1))
    a = runtime.campus_operations_commands
    session = a.create_attendance(teacher, inst.id, lesson.id)
    absence = a.submit_absence(application.account_id, inst.id, session.id, 'Motif fictif confidentiel')
    q = runtime.campus_operations_queries
    assert [x.id for x in q.absence_requests(application.account_id, inst.id)] == [absence.id]
    assert [x.id for x in q.absence_requests(teacher, inst.id)] == [absence.id]
    assert not q.absence_requests(other_teacher, inst.id)
    with pytest.raises(PermissionError):
        q.absence_requests(auditor, inst.id)


def test_teacher_cannot_create_institution_wide_calendar_event(teaching_fixture):
    _, inst, _, cohort, _, off, teacher, _, _, _, _ = teaching_fixture
    now = datetime.now(UTC)
    a = runtime.campus_operations_commands
    with pytest.raises(PermissionError):
        a.create_event(teacher, inst.id, 'event', 'Événement fictif', now, now+timedelta(hours=1))
    event = a.create_event(teacher, inst.id, 'session', 'Séance fictive', now,
                           now+timedelta(hours=1), offering_id=off.id)
    assert event.cohort_id == cohort.id


@pytest.mark.parametrize('path', [
    '/v1/teaching/institutions/fictif/me/offerings',
    '/v1/assignments/institutions/fictif/offerings/course/student-assignments',
    '/v1/academic-delivery/institutions/fictif/offerings/course/me/eligibility',
    '/v1/campus-operations/institutions/fictif/absence-requests',
    '/v1/gradebook/institutions/fictif/gradebooks/book/my-result',
    '/v1/jury/institutions/fictif/sessions/session/outcomes',
])
def test_pedagogy_private_responses_are_not_http_cached(path):
    from fastapi.testclient import TestClient
    from app.main import app
    response = TestClient(app).get(path)
    assert response.headers.get('cache-control') == 'no-store'
