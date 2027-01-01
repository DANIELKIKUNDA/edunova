"""Independent authorization and persistence checks for university pedagogy."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from marks import exempt
from app.modules.campus.domain.model import CampusRole, UnitKind, MembershipState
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


def test_student_can_read_published_canonical_result_after_course_validated(teaching_fixture):
    owner, inst, application, _, course, off, teacher, _, _, _, _ = teaching_fixture
    runtime.academic_delivery_commands.bind_offering(owner, inst.id, off.id, course.id)
    runtime.teaching_commands.publish_offering(teacher, inst.id, off.id, off.row_version)
    g = runtime.gradebook_commands
    book = g.create(teacher, inst.id, off.id)
    part = g.add_component(teacher, inst.id, book.id, title='Examen fictif', kind='exam',
                           weight_percent=100, max_score=20)
    book = g.open(teacher, inst.id, book.id, book.row_version)
    g.set_mark(teacher, inst.id, book.id, part.id, application.account_id, score=16)
    with pytest.raises(PermissionError):
        runtime.gradebook_queries.result(application.account_id, inst.id, book.id)
    book = g.lock(teacher, inst.id, book.id, book.row_version)
    g.publish(teacher, inst.id, book.id, book.row_version)
    result = runtime.gradebook_queries.result(application.account_id, inst.id, book.id)
    assert result.complete and result.passed and result.percent == 80
    with pytest.raises(PermissionError):
        runtime.academic_delivery_queries.assert_student_eligible(application.account_id, inst.id, off.id)


def test_teaching_read_projections_hide_drafts_and_other_faculty(teaching_fixture):
    owner, inst, applicant, _, course, off, teacher, other_teacher, own_admin, other_admin, _ = teaching_fixture
    q = runtime.teaching_queries
    assert len(q.course_catalog(own_admin, inst.id)) == 1
    with pytest.raises(PermissionError):
        q.course_catalog(applicant.account_id, inst.id)
    assert {r['account_id'] for r in q.eligible_teachers(own_admin,inst.id,off.id)} == {teacher}
    with pytest.raises(PermissionError):
        q.eligible_teachers(other_admin,inst.id,off.id)
    with pytest.raises(PermissionError):
        runtime.teaching_commands.assign_teacher(own_admin,inst.id,off.id,teacher_account_id=other_teacher)
    assert any(r['id']==course.id for r in runtime.academic_delivery_queries.binding_options(own_admin,inst.id,off.id)['courses'])
    with pytest.raises(PermissionError):
        runtime.academic_delivery_queries.binding_options(other_admin,inst.id,off.id)
    runtime.teaching_commands.publish_offering(teacher,inst.id,off.id,off.row_version)
    sy=runtime.teaching_commands.create_syllabus(teacher,inst.id,off.id,title='Plan fictif')
    topic=runtime.teaching_commands.add_syllabus_topic(teacher,inst.id,sy.id,title='Sujet fictif')
    assert q.syllabi(teacher,inst.id,off.id)[0]['topics'][0].id==topic.id
    assert not q.syllabi(applicant.account_id,inst.id,off.id)
    runtime.teaching_commands.approve_syllabus(teacher,inst.id,sy.id,sy.row_version)
    assert q.syllabi(applicant.account_id,inst.id,off.id)[0]['topics'][0].id==topic.id


def test_gradebook_read_board_only_staff_and_own_student_view(teaching_fixture):
    owner, inst, applicant, _, course, off, teacher, other_teacher, _, _, _ = teaching_fixture
    runtime.academic_delivery_commands.bind_offering(owner,inst.id,off.id,course.id)
    runtime.teaching_commands.publish_offering(teacher,inst.id,off.id,off.row_version)
    q=runtime.gradebook_queries
    assert q.staff_detail(teacher,inst.id,off.id)['gradebook'] is None
    assert q.staff_detail(teacher,inst.id,off.id)['students'][0]['account_id']==applicant.account_id
    with pytest.raises(PermissionError):
        q.staff_detail(other_teacher,inst.id,off.id)
    with pytest.raises(PermissionError):
        q.staff_detail(applicant.account_id,inst.id,off.id)
    g=runtime.gradebook_commands
    book=g.create(teacher,inst.id,off.id)
    part=g.add_component(teacher,inst.id,book.id,title='Examen',kind='exam',weight_percent=100,max_score=20)
    book=g.open(teacher,inst.id,book.id,book.row_version)
    g.set_mark(teacher,inst.id,book.id,part.id,applicant.account_id,score=12)
    board=q.staff_detail(teacher,inst.id,off.id)
    assert len(board['components'])==1 and board['marks'][0].score==12
    with pytest.raises(PermissionError):
        q.student_view(applicant.account_id,inst.id,off.id)
    book=g.lock(teacher,inst.id,book.id,book.row_version)
    g.publish(teacher,inst.id,book.id,book.row_version)
    assert q.student_view(applicant.account_id,inst.id,off.id).percent==60


def test_cancelled_or_completed_lesson_cannot_be_rewritten(teaching_fixture):
    _, inst, _, _, _, off, teacher, _, _, _, _ = teaching_fixture
    t = runtime.teaching_commands
    t.publish_offering(teacher, inst.id, off.id, off.row_version)
    now = datetime.now(UTC)
    first = t.add_session(teacher, inst.id, off.id, title='Annulation fictive',
                         starts_at=now, ends_at=now+timedelta(hours=1))
    cancelled = t.cancel_session(teacher,inst.id, first.id, first.row_version)
    with pytest.raises(ValueError):
        t.complete_session(teacher,inst.id,first.id,summary='Réécriture',expected_version=cancelled.row_version)
    assert runtime.teaching_repo.session(inst.id,first.id).state.value == 'cancelled'
    second = t.add_session(teacher, inst.id, off.id, title='Cours fictif',
                         starts_at=now+timedelta(hours=1), ends_at=now+timedelta(hours=2))
    completed = t.complete_session(teacher,inst.id,second.id,summary='Résumé initial',expected_version=second.row_version)
    with pytest.raises(ValueError):
        t.complete_session(teacher,inst.id,second.id,summary='Réécriture',expected_version=completed.row_version)
    assert runtime.teaching_repo.session(inst.id,second.id).summary == 'Résumé initial'


def test_teaching_http_contract_with_real_jwt_and_sql_persistence(teaching_fixture):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.modules.identity.application.inputs import RegisterInput
    owner, inst, _, _, course, off, _, _, _, _, _ = teaching_fixture
    def actor(role):
        label = 'lot3jwt-' + uuid4().hex
        account, tokens = runtime.identity_commands.register(RegisterInput(
            display_name=label,email=label+'@example.test',phone_number=None,
            password='Password123!',device_name='pytest'))
        runtime.campus_commands.invite_member(owner,inst.id,account_id=account.id,role=role)
        runtime.campus_commands.accept_invitation(account.id,inst.id)
        return account.id, {'Authorization':'Bearer '+tokens.access_token}
    teacher, headers = actor(CampusRole.TEACHER)
    _, auditor = actor(CampusRole.AUDITOR)
    runtime.teaching_commands.assign_teacher(owner,inst.id,off.id,teacher_account_id=teacher)
    runtime.academic_delivery_commands.bind_offering(owner,inst.id,off.id,course.id)
    runtime.teaching_commands.publish_offering(teacher,inst.id,off.id,off.row_version)
    prefix = f'/v1/teaching/institutions/{inst.id}'
    client = TestClient(app)
    resp = client.get(prefix+'/me/offerings',headers=headers)
    assert resp.status_code == 200 and resp.json()[0]['id'] == off.id
    assert resp.headers['cache-control']=='no-store'
    resp = client.get(prefix+f'/offerings/{off.id}',headers=auditor)
    assert resp.status_code == 403
    now = datetime.now(UTC)
    payload = {'title':'Séance HTTP persistée','starts_at':now.isoformat(),'ends_at':(now+timedelta(hours=1)).isoformat()}
    resp=client.post(prefix+f'/offerings/{off.id}/sessions',headers=headers,json=payload)
    assert resp.status_code==200,resp.text
    session=resp.json()
    assert runtime.teaching_repo.session(inst.id,session['id']).title==payload['title']
    detail=client.get(prefix+f'/offerings/{off.id}',headers=headers).json()
    assert detail['sessions'][0]['id']==session['id']
    assert client.post(prefix+f"/sessions/{session['id']}/cancel",headers=auditor,json={'expected_version':1}).status_code==403
    assert client.post(prefix+f"/sessions/{session['id']}/cancel",headers=headers,json={'expected_version':1}).status_code==200
    assert runtime.teaching_repo.session(inst.id,session['id']).state.value=='cancelled'


def test_attendance_board_has_named_roster_and_only_own_student_record(teaching_fixture):
    owner, inst, applicant, _, course, off, teacher, other_teacher, _, other_admin, auditor = teaching_fixture
    runtime.academic_delivery_commands.bind_offering(owner,inst.id,off.id,course.id)
    t=runtime.teaching_commands
    t.publish_offering(teacher,inst.id,off.id,off.row_version)
    now=datetime.now(UTC)
    lesson=t.add_session(teacher,inst.id,off.id,title='Présences fictives',starts_at=now,ends_at=now+timedelta(hours=1))
    q=runtime.campus_operations_queries
    a=runtime.campus_operations_commands
    session=a.create_attendance(teacher,inst.id,lesson.id)
    board=q.attendance_board(teacher,inst.id,lesson.id)
    assert board['session'].id==session.id
    assert board['roster'][0]['account_id']==applicant.account_id
    assert board['roster'][0]['display_name'] and board['roster'][0]['matricule']
    assert board['roster'][0]['record'] is None
    own=q.attendance_board(applicant.account_id,inst.id,lesson.id)
    assert own['roster']==[] and own['record'] is None
    for actor in (other_teacher, other_admin, auditor):
        with pytest.raises(PermissionError):
            q.attendance_board(actor,inst.id,lesson.id)
    opened=a.open(teacher,inst.id,session.id,session.row_version)
    a.close(teacher,inst.id,session.id,opened.row_version)
    board=q.attendance_board(teacher,inst.id,lesson.id)
    assert board['roster'][0]['record'].status.value=='absent'
    own=q.attendance_board(applicant.account_id,inst.id,lesson.id)
    assert own['roster']==[] and own['record'].status.value=='absent'


def test_student_assessment_board_shows_schedule_not_unpublished_marks(teaching_fixture):
    owner, inst, applicant, _, course, off, teacher, other_teacher, _, _, _ = teaching_fixture
    runtime.academic_delivery_commands.bind_offering(owner,inst.id,off.id,course.id)
    runtime.teaching_commands.publish_offering(teacher,inst.id,off.id,off.row_version)
    g=runtime.gradebook_commands
    book=g.create(teacher,inst.id,off.id)
    part=g.add_component(teacher,inst.id,book.id,title='Examen',kind='exam',weight_percent=100,max_score=20)
    now=datetime.now(UTC)
    exam=g.create_exam_session(teacher,inst.id,book.id,part.id,kind='regular',starts_at=now,ends_at=now+timedelta(hours=1),room='Salle A')
    book=g.open(teacher,inst.id,book.id,book.row_version)
    g.set_mark(teacher,inst.id,book.id,part.id,applicant.account_id,score=12)
    q=runtime.gradebook_queries
    board=q.student_assessment_board(applicant.account_id,inst.id,off.id)
    assert board['result'] is None
    assert board['sessions'][0]['session'].id==exam.id
    assert board['sessions'][0]['title']=='Examen'
    assert not {'marks','students'} & board.keys()
    with pytest.raises(PermissionError):
        q.student_assessment_board(other_teacher,inst.id,off.id)
    book=g.lock(teacher,inst.id,book.id,book.row_version)
    g.publish(teacher,inst.id,book.id,book.row_version)
    assert q.student_assessment_board(applicant.account_id,inst.id,off.id)['result'].percent==60


def test_cancelled_teaching_session_cannot_create_attendance(teaching_fixture):
    owner, inst, applicant, _, course, off, teacher, _, _, _, _ = teaching_fixture
    runtime.academic_delivery_commands.bind_offering(owner,inst.id,off.id,course.id)
    runtime.teaching_commands.publish_offering(teacher,inst.id,off.id,off.row_version)
    now=datetime.now(UTC)
    lesson=runtime.teaching_commands.add_session(teacher,inst.id,off.id,title='Cours annulé',starts_at=now,ends_at=now+timedelta(hours=1))
    runtime.teaching_commands.cancel_session(teacher,inst.id,lesson.id,lesson.row_version)
    with pytest.raises(ValueError,match='attendance_teaching_session_cancelled'):
        runtime.campus_operations_commands.create_attendance(teacher,inst.id,lesson.id)


def test_suspended_jury_member_vote_does_not_attain_quorum(teaching_fixture):
    owner,inst,applicant,cohort,course,off,teacher,*_=teaching_fixture
    student=runtime.student_record_repo.by_account(inst.id,applicant.account_id)
    exempt(student.id)
    second=member(owner,inst,CampusRole.ACADEMIC_ADMIN)
    jury=runtime.jury_commands
    session=jury.create(owner,inst.id,cohort.id,cohort.academic_period_id,student.curriculum_id,'Délibération',0,quorum=2)
    with pytest.raises(ValueError,match='jury_member_not_eligible'):
        jury.add_member(owner,inst.id,session.id,applicant.account_id)
    jury.add_member(owner,inst.id,session.id,owner,'president')
    jury.add_member(owner,inst.id,session.id,second)
    jury.evaluate(owner,inst.id,session.id,student.id,'Résultats vérifiés')
    jury.vote(owner,inst.id,session.id,student.id,'approve','Conforme')
    jury.vote(second,inst.id,session.id,student.id,'approve','Conforme')
    membership=runtime.campus_repo.membership(inst.id,second)
    runtime.campus_commands.set_member_state(owner,inst.id,second,MembershipState.SUSPENDED,membership.row_version)
    with pytest.raises(ValueError,match='jury_quorum_not_reached'):
        jury.lock(owner,inst.id,session.id,session.row_version)
    assert runtime.jury_repo.get(inst.id,session.id).state.value=='draft'


def test_jury_named_board_and_private_published_student_decision(teaching_fixture):
    owner,inst,applicant,cohort,course,off,teacher,*_=teaching_fixture
    student=runtime.student_record_repo.by_account(inst.id,applicant.account_id)
    exempt(student.id)
    j=runtime.jury_commands
    q=runtime.jury_queries
    options=q.options(owner,inst.id)
    assert any(x['cohort_id']==cohort.id and x['curriculum_id']==student.curriculum_id for x in options)
    assert not q.student_decisions(applicant.account_id,inst.id)
    s=j.create(owner,inst.id,cohort.id,cohort.academic_period_id,student.curriculum_id,'Délibération test',0)
    assert [x.id for x in q.sessions(owner,inst.id)]==[s.id]
    board=q.board(owner,inst.id,s.id)
    assert board['students'][0]['student_id']==student.id and board['students'][0]['matricule']==student.matricule
    with pytest.raises(PermissionError):
        q.board(applicant.account_id,inst.id,s.id)
    j.add_member(owner,inst.id,s.id,owner,'president')
    j.evaluate(owner,inst.id,s.id,student.id,'Résultats vérifiés')
    j.vote(owner,inst.id,s.id,student.id,'approve','Conforme')
    s=j.lock(owner,inst.id,s.id,s.row_version)
    j.generate_minutes(owner,inst.id,s.id)
    assert not q.student_decisions(applicant.account_id,inst.id)
    s=j.publish(owner,inst.id,s.id,s.row_version)
    result=q.student_decisions(applicant.account_id,inst.id)
    assert result[0]['session'].id==s.id and result[0]['outcome'].student_id==student.id
    with pytest.raises(PermissionError):
        q.student_decisions(teacher,inst.id)
