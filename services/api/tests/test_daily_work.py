"""The day of work: what waits, for whom, and nothing a member may not see."""
from datetime import date, datetime
from types import SimpleNamespace as Obj
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.main import app
from app.modules.admissions_center.domain.model import ReviewState
from app.modules.admissions_center.domain.policies import review_stage
from app.modules.campus.domain.model import CampusRole
from app.modules.daily_work.domain.model import applications_waiting, registrations_waiting, students_to_contact
from app.modules.service_desk.domain.model import RequestKind
from app.runtime import runtime
from test_student_finance_phase6 import finance_student
from test_student_overview import staff

client = TestClient(app)


def test_every_review_state_has_a_stage():
    assert {state: review_stage(state) for state in ('pending', 'complete', 'admitted')} == {
        'pending': 'to_check', 'complete': 'to_decide', 'admitted': 'settled'}
    assert {review_stage(s) for s in ReviewState} == {'to_check', 'to_decide', 'settled'}


def test_applications_are_counted_by_what_they_need_and_inside_the_scope():
    sent = lambda id, campaign, day: Obj(id=id, campaign_id=campaign, submitted_at=datetime(2026, 12, day))
    rows = [sent('new', 'med', 26), sent('checked', 'med', 1), sent('done', 'med', 1), sent('other', 'bio', 1)]
    stages, programmes = {'checked': 'to_decide', 'done': 'settled'}, {'med': 'm', 'bio': 'b'}
    count = lambda units: applications_waiting(rows, stages, programmes, units, date(2026, 12, 31))
    assert count(None) == {'to_check': 2, 'to_decide': 1, 'oldest_days': 30}
    assert count({'m'}) == {'to_check': 1, 'to_decide': 1, 'oldest_days': 5}
    assert count({'x'}) == {'to_check': 0, 'to_decide': 0, 'oldest_days': None}


def test_the_promotion_with_most_missing_registrations_comes_first():
    found = registrations_waiting([('a', 120, 114), ('b', 95, 76)], {'a': 'BAC1', 'b': 'BAC2'})
    assert found['missing'] == 25 and [c['name'] for c in found['cohorts']] == ['BAC2', 'BAC1']


def test_a_student_appears_once_with_the_most_serious_case():
    case = lambda id, student, severity, day: Obj(id=id, student_id=student, severity=severity, created_at=day)
    cases = [case('1', 's', 'low', 1), case('2', 's', 'high', 2), case('3', 't', 'medium', 1), case('4', 'gone', 'high', 1)]
    students = {'s': Obj(program_unit_id='m'), 't': Obj(program_unit_id='b')}
    assert [c.id for c in students_to_contact(cases, students, None)] == ['2', '3']
    assert [c.id for c in students_to_contact(cases, students, {'b'})] == ['3']


def test_the_day_over_http_follows_the_boxes_and_a_request_goes_to_its_end():
    owner, inst, applicant, student, *_ = finance_student('dw' + uuid4().hex[:6])
    base, desk = f'/v1/daily-work/institutions/{inst.id}', f'/v1/service-desk/institutions/{inst.id}/requests'
    registrar, teacher, cashier = (staff(owner, inst.id, role) for role in (
        CampusRole.REGISTRAR, CampusRole.TEACHER, CampusRole.CASHIER))
    request = runtime.service_desk_commands.create(
        applicant.account_id, inst.id, student.id, 'admin_correction', 'Correction du nom', 'Une lettre manque')

    response = client.get(base + '/today', headers=registrar)
    day = response.json()
    assert response.headers['cache-control'] == 'no-store'
    assert day['requests']['new'] == 1 and day['requests']['items'][0]['student']['id'] == student.id
    assert day['registrations']['missing'] == 0 and day['registrations']['cohorts'][0]['registered'] == 1
    assert day['admissions'] == {'to_check': 0, 'to_decide': 0, 'oldest_days': None}
    assert set(client.get(base + '/today', headers=teacher).json()) == {'date', 'follow_up'}
    assert 'requests' not in client.get(base + '/today', headers=cashier).json()
    assert client.get(base + '/requests', headers=teacher).status_code == 403
    assert client.get(f'/v1/daily-work/institutions/{uuid4().hex}/today', headers=registrar).status_code == 403

    def move(path, body, status=200):
        answer = client.post(f'{desk}/{request.id}/{path}', headers=registrar, json=body)
        assert answer.status_code == status, answer.text
        return answer.json()

    move('transition', {'state': 'in_review', 'expected_version': 1})
    move('settle', {'expected_version': 2, 'note': 'Nom corrigé'}, 400)  # not approved yet
    move('transition', {'state': 'approved', 'expected_version': 2})
    assert client.get(base + '/requests', headers=registrar).json()['counts']['to_prepare'] == 1
    move('settle', {'expected_version': 3, 'note': ' '}, 400)
    assert move('settle', {'expected_version': 3, 'note': 'Nom corrigé'})['state'] == 'fulfilled'
    assert client.get(base + '/requests', headers=registrar).json()['items'] == []


def test_an_attestation_never_ends_without_its_document():
    owner, inst, applicant, student, *_ = finance_student('dx' + uuid4().hex[:6])
    desk = runtime.service_desk_commands
    request = desk.create(applicant.account_id, inst.id, student.id, 'attestation', 'Attestation', '')
    for version, state in ((1, 'in_review'), (2, 'approved')):
        desk.transition(owner, inst.id, request.id, state, version)
    with pytest.raises(ValueError, match='service_request_document_required'):
        desk.settle(owner, inst.id, request.id, 3, 'Fait')
    template = runtime.official_documents_commands.create_template(owner, inst.id, 'attestation', 'v1', 'Attestation')
    runtime.official_documents_commands.publish_template(owner, inst.id, template.id)
    document, _ = runtime.official_documents_commands.issue(owner, inst.id, request.id, 'Attestation de fréquentation')
    assert document.pdf_bytes.startswith(b'%PDF')
    assert runtime.service_desk_queries.get(owner, inst.id, request.id).state == 'fulfilled'


@pytest.mark.parametrize('kind', [k.value for k in RequestKind])
def test_every_kind_of_request_can_be_sent(kind):
    owner, inst, applicant, student, *_ = finance_student('dk' + uuid4().hex[:6])
    sent = runtime.service_desk_commands.create(applicant.account_id, inst.id, student.id, kind, 'Demande', '')
    assert runtime.daily_work_queries.request_queue(owner, inst.id)['items'][0]['id'] == sent.id


def test_the_day_costs_the_same_whatever_the_number_of_requests():
    owner, inst, applicant, student, *_ = finance_student('dy' + uuid4().hex[:6])
    engine, statements = runtime.sessions().get_bind(), []
    listen = lambda conn, cursor, statement, *_: statements.append(statement)

    def cost():
        statements.clear()
        event.listen(engine, 'before_cursor_execute', listen)
        try:
            runtime.daily_work_queries.today(owner, inst.id)
        finally:
            event.remove(engine, 'before_cursor_execute', listen)
        assert not [s for s in statements if not s.lstrip().upper().startswith('SELECT')]
        return len(statements)

    def ask(times):
        for n in range(times):
            runtime.service_desk_commands.create(applicant.account_id, inst.id, student.id, 'other', f'Question {n}', '')

    ask(1)
    one = cost()
    ask(6)
    assert cost() == one <= 25
