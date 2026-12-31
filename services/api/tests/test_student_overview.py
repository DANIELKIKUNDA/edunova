"""One screen for a student's file: rights per role, attention points, no double counting."""
from datetime import date
from types import SimpleNamespace as Obj
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.main import app
from app.modules.campus.domain.model import CampusRole
from app.modules.identity.application.inputs import RegisterInput
from app.modules.access_control.application.contracts import default_rights
from app.modules.student_overview.domain.access import Section, ensure_readable, readable_sections
from app.modules.student_overview.domain.model import (
    Balance, attendance_percent, attention_points, distinct_courses, progress, search_text)
from app.runtime import runtime
from test_student_finance_phase6 import finance_student

client = TestClient(app)


def sections(role):
    return readable_sections(default_rights(role).permissions_for('any'), own_file=False)


def test_the_starting_point_lets_the_registrar_see_the_file_but_not_the_amounts():
    seen = sections('registrar')
    assert Section.ACADEMICS in seen and Section.FINANCE_STATUS in seen and Section.FINANCE not in seen
    cashier = sections('cashier')
    assert Section.FINANCE in cashier and not cashier & {Section.ACADEMICS, Section.CONTACTS, Section.HISTORY}


@pytest.mark.parametrize('role', ['teacher', 'auditor', 'student', 'unknown'])
def test_other_roles_cannot_open_someone_else_s_file(role):
    with pytest.raises(PermissionError):
        ensure_readable(sections(role))


def test_a_student_reads_all_of_their_own_file():
    assert readable_sections((), own_file=True) == frozenset(Section)


def points(state='active', registered=True, balances=(), requests=(), situations=()):
    return [(p.code, bool(p.blocks)) for p in attention_points(
        student_state=state, registered_this_year=registered, balances=balances, requests=requests,
        situations=situations)]


def test_attention_points_say_what_blocks_and_what_only_reminds():
    owed = Balance('USD', 450, 300, 0, date(2027, 1, 15))
    late = Balance('USD', 450, 300, 150, None)
    unpaid = lambda *stops: Obj(code='payment_overdue', label='Retard', stops=frozenset(stops))
    assert points() == []
    assert points(registered=False) == [('registration_missing', True)]
    assert points(state='suspended', registered=False) == [('student_suspended', True)]
    assert points(balances=[owed]) == [('payment_due', False)]
    assert points(balances=[owed, late], requests=[Obj(state='action_required')], situations=[unpaid()]) == [
        ('request_waiting_for_student', False), ('payment_overdue', False)]
    assert points(balances=[late], situations=[unpaid('transcript')]) == [('payment_overdue', True)]


def test_courses_copied_by_a_new_year_count_once_at_their_best():
    line = lambda course, state: Obj(curriculum_course_id=course, state=state, credits=5.0)
    courses = distinct_courses([line('a', 'validated'), line('b', 'failed'), line('a', 'enrolled'), line('b', 'enrolled')])
    assert [c.state for c in courses] == ['validated', 'enrolled']
    assert (progress(courses).earned, progress(courses).total) == (5, 10)


def test_attendance_ignores_excused_absences():
    assert attendance_percent(['present', 'late', 'absent', 'justified']) == 67
    assert attendance_percent(['justified']) is None


def test_a_search_needs_two_characters():
    with pytest.raises(ValueError, match='student_search_too_short'):
        search_text(' a ')


def staff(owner, institution, role):
    label = 'ov-' + uuid4().hex
    account, tokens = runtime.identity_commands.register(RegisterInput(
        display_name=label, email=label + '@example.test', phone_number=None, password='Password123!', device_name='pytest'))
    runtime.campus_commands.invite_member(owner, institution, account_id=account.id, role=role)
    runtime.campus_commands.accept_invitation(account.id, institution)
    return {'Authorization': 'Bearer ' + tokens.access_token}


def test_the_same_file_read_by_different_roles_over_http():
    owner, inst, applicant, student, *_ = finance_student('ov' + uuid4().hex[:6])
    base = f'/v1/student-overview/institutions/{inst.id}/students'
    registrar, cashier, teacher = (staff(owner, inst.id, role) for role in (
        CampusRole.REGISTRAR, CampusRole.CASHIER, CampusRole.TEACHER))

    found = client.get(base, headers=registrar, params={'q': student.matricule[-6:]})
    assert found.headers['cache-control'] == 'no-store'
    assert [s['id'] for s in found.json()['students']] == [student.id]
    assert client.get(base, headers=registrar, params={'q': '%%'}).json()['students'] == []

    file = client.get(f'{base}/{student.id}', headers=registrar).json()
    assert file['finance'] == {'up_to_date': True}
    assert len(file['academics']['courses']) == 131 and file['academics']['progress']['earned'] == 0
    assert [p['code'] for p in file['attention']] == ['payment_due']
    assert file['registrations'][0]['state'] == 'enrolled' and file['history']

    money = client.get(f'{base}/{student.id}', headers=cashier).json()
    assert money['finance']['balances'][0]['remaining_minor'] == 300000
    assert not {'academics', 'contacts', 'history', 'documents', 'requests'} & money.keys()

    for url in (base + '?q=student', f'{base}/{student.id}', f'{base}/{uuid4().hex}'):
        assert client.get(url, headers=teacher).status_code == 403
    assert client.get(f'{base}/me', headers=teacher).status_code == 404
    assert client.get(f'{base}/{uuid4().hex}', headers=registrar).status_code == 404

    own = runtime.student_overview_queries.my_overview(applicant.account_id, inst.id)
    assert own['student']['id'] == student.id and own['finance']['balances']
    other_owner, other, *_ = finance_student('ox' + uuid4().hex[:6])
    with pytest.raises(PermissionError):
        runtime.student_overview_queries.overview(owner, other.id, student.id)
    with pytest.raises(ValueError, match='student_record_not_found'):
        runtime.student_overview_queries.overview(other_owner, other.id, student.id)


def test_reading_a_file_costs_the_same_whatever_its_size_and_writes_nothing():
    owner, inst, _, student, *_ = finance_student('oq' + uuid4().hex[:6])
    statements = []
    engine = runtime.sessions.kw['bind'] if hasattr(runtime.sessions, 'kw') else runtime.sessions().get_bind()
    listen = lambda conn, cursor, statement, *_: statements.append(statement)
    event.listen(engine, 'before_cursor_execute', listen)
    try:
        runtime.student_overview_queries.overview(owner, inst.id, student.id)
    finally:
        event.remove(engine, 'before_cursor_execute', listen)
    assert 0 < len(statements) <= 25
    assert all(s.lstrip().upper().startswith('SELECT') for s in statements)


def test_the_registrar_prepares_but_does_not_decide():
    owner, inst, _, student, *_ = finance_student('or' + uuid4().hex[:6])
    label = 'reg-' + uuid4().hex
    account, _ = runtime.identity_commands.register(RegisterInput(
        display_name=label, email=label + '@example.test', phone_number=None, password='Password123!', device_name='pytest'))
    runtime.campus_commands.invite_member(owner, inst.id, account_id=account.id, role=CampusRole.REGISTRAR)
    runtime.campus_commands.accept_invitation(account.id, inst.id)
    assert runtime.admission_center_queries.queue(account.id, inst.id) is not None
    with pytest.raises(PermissionError):
        runtime.admission_center_commands.decide(account.id, inst.id, student.admission_review_id, 1, 'admitted')
    with pytest.raises(PermissionError, match='governance'):
        runtime.official_documents_commands.create_template(account.id, inst.id, 'attestation', 'v1', 'Modèle')
    with pytest.raises(PermissionError):
        runtime.student_finance_queries.board(account.id, inst.id)
