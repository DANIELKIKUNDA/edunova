"""The day of work: what waits, for whom, and nothing a member may not see."""
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace as Obj
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from marks import exempt
from app.main import app
from app.modules.admissions_center.domain.model import ReviewState
from app.modules.admissions_center.domain.policies import review_stage
from app.modules.campus.application.access import CampusAccessQueries
from app.modules.campus.domain.model import CampusRole
from app.modules.daily_work.domain.model import (
    admissions_overview, applications_waiting, marks_to_complete, overdue_summary, registrations_waiting,
    money_overview, registrations_without_fees, students_to_contact)
from app.modules.service_desk.domain.model import RequestKind
from app.runtime import runtime
from test_student_finance_phase6 import finance_student
from test_student_overview import staff
from test_university_lot2_security import member
from test_university_lot3_security import teaching_fixture  # noqa: F401 (fixture)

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
    case = lambda id, student, severity, day: Obj(id=id, student_id=student, severity=severity, created_at=day,
                                                     assigned_to='colleague' if id == '4' else None, created_by='chief')
    cases = [case('1', 's', 'low', 1), case('2', 's', 'high', 2), case('3', 't', 'medium', 1), case('4', 'gone', 'high', 1)]
    students = {'s': Obj(program_unit_id='m', cohort_id='m1'), 't': Obj(program_unit_id='b', cohort_id='b1')}
    assert [c.id for c in students_to_contact(cases, students, None)] == ['2', '3']
    assert [c.id for c in students_to_contact(cases, students, {'b'})] == ['3']


def test_a_teacher_contacts_only_the_students_they_teach_or_were_given():
    case = lambda id, student, **who: Obj(id=id, student_id=student, severity='low', created_at=1,
                                          **{'assigned_to': None, 'created_by': 'chief', **who})
    students = {s: Obj(program_unit_id='m', cohort_id=c) for s, c in (('a', 'm1'), ('b', 'm2'), ('c', 'm3'))}
    cases = [case('1', 'a'), case('2', 'b'), case('3', 'c', assigned_to='rose')]
    seen = lambda actor, *cohorts: [c.id for c in students_to_contact(cases, students, frozenset(), actor, set(cohorts))]
    assert seen('rose', 'm1') == ['1', '3']
    assert seen('paul') == []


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
    assert cost() == one <= 65  # the owner sees every subject


def test_a_test_nobody_is_marked_for_is_no_reproach():
    marked = [('c', 'k1', 'Interrogation', 's1')]
    assert marks_to_complete(marked, {'c': frozenset({'s1', 's2', 's3'})}) == [
        {'offering_id': 'c', 'title': 'Interrogation', 'missing': 2}]
    assert marks_to_complete(marked, {'c': frozenset({'s1'})}) == marks_to_complete([], {'c': frozenset({'s1'})}) == []


def test_the_teacher_s_day_speaks_only_of_their_own_courses(teaching_fixture):
    owner, inst, applicant, cohort, course, offering, teacher, colleague, _, _, _ = teaching_fixture
    day = lambda who: runtime.daily_work_queries.today(who, inst.id).get('teaching')
    assert day(teacher) is None  # the course is not published yet
    runtime.academic_delivery_commands.bind_offering(owner, inst.id, offering.id, course.id)
    runtime.teaching_commands.publish_offering(teacher, inst.id, offering.id, offering.row_version)
    now, hour = datetime.now(UTC), timedelta(hours=1)
    lesson = lambda title, start: runtime.teaching_commands.add_session(
        teacher, inst.id, offering.id, title=title, starts_at=start, ends_at=start + hour)
    past, soon = lesson('Hier', now - 24 * hour), lesson('Demain', now + 24 * hour)
    lesson('Dans un mois', now + 720 * hour)

    work = runtime.assignments_commands.create(teacher, inst.id, offering.id, title='TP 1', due_at=now + hour, max_attempts=2)
    runtime.assignments_commands.publish(teacher, inst.id, work.id, work.row_version)
    for text in ('Premier essai', 'Second essai'):
        copy = runtime.assignments_commands.submit(applicant.account_id, inst.id, work.id, text_content=text)
    call = runtime.campus_operations_commands.create_attendance(teacher, inst.id, past.id)
    absence = runtime.campus_operations_commands.submit_absence(applicant.account_id, inst.id, call.id, 'Malade')

    found = day(teacher)
    assert found['courses'] == 1 and found['marks'] == []
    assert [x['title'] for x in found['lessons']] == ['Demain'] and found['lessons'][0]['course'] == 'Cours fictif'
    assert [x['id'] for x in found['reports']] == [past.id]
    assert [(x['title'], x['copies']) for x in found['copies']] == [('TP 1', 1)]  # two attempts, one student
    assert found['absences'] == [{'lesson_id': past.id, 'course': 'Cours fictif', 'requests': 1}]
    assert day(colleague) is None and day(owner) is None

    book = runtime.gradebook_commands.create(teacher, inst.id, offering.id)
    test = runtime.gradebook_commands.add_component(
        teacher, inst.id, book.id, title='Interrogation', kind='test', weight_percent=100, max_score=20)
    book = runtime.gradebook_commands.open(teacher, inst.id, book.id, book.row_version)
    classmate = member(owner, inst, CampusRole.STUDENT)
    runtime.campus_commands.enroll(owner, inst.id, cohort_id=cohort.id, student_account_id=classmate)
    assert day(teacher)['marks'] == []
    runtime.gradebook_commands.set_mark(teacher, inst.id, book.id, test.id, applicant.account_id, score=12)
    assert day(teacher)['marks'] == [
        {'offering_id': offering.id, 'title': 'Interrogation', 'missing': 1, 'course': 'Cours fictif'}]

    runtime.assignments_commands.validate_grade(teacher, inst.id, copy.id, final_score=14)
    runtime.teaching_commands.complete_session(teacher, inst.id, past.id, summary='Chapitre 1', expected_version=past.row_version)
    runtime.campus_operations_commands.decide_absence(teacher, inst.id, absence.id, 'approved', 'Certificat', absence.row_version)
    done = day(teacher)
    assert done['copies'] == done['reports'] == done['absences'] == []


def test_a_box_unticked_leaves_the_teacher_s_day(teaching_fixture):
    owner, inst, _, _, course, offering, teacher, *_ = teaching_fixture
    runtime.academic_delivery_commands.bind_offering(owner, inst.id, offering.id, course.id)
    runtime.teaching_commands.publish_offering(teacher, inst.id, offering.id, offering.row_version)
    role = next(p for p in runtime.access_queries.settings(owner, inst.id)['profiles'] if p['key'] == 'teacher')
    runtime.access_commands.change_profile(owner, inst.id, 'teacher', role['title'], [
        p for p in role['permissions'] if not p.startswith('marks.')], role['row_version'])
    found = runtime.daily_work_queries.today(teacher, inst.id)['teaching']
    assert 'marks' not in found and 'copies' in found


def test_the_student_s_day_holds_their_lessons_works_exams_and_what_to_settle(teaching_fixture):
    owner, inst, applicant, cohort, course, offering, teacher, *_ = teaching_fixture
    me = applicant.account_id
    day = lambda who=me: runtime.daily_work_queries.today(who, inst.id)
    assert set(day()) == {'date', 'learning'}
    runtime.academic_delivery_commands.bind_offering(owner, inst.id, offering.id, course.id)
    runtime.teaching_commands.publish_offering(teacher, inst.id, offering.id, offering.row_version)
    now, hour = datetime.now(UTC), timedelta(hours=1)
    runtime.teaching_commands.add_session(
        teacher, inst.id, offering.id, title='En cours', starts_at=now - hour, ends_at=now + hour)

    def give(title, publish=True, **dates):
        work = runtime.assignments_commands.create(teacher, inst.id, offering.id, title=title, **dates)
        return runtime.assignments_commands.publish(teacher, inst.id, work.id, work.row_version) if publish else work
    late = give('En retard, encore accepté', due_at=now - hour)
    closed = give('Fermé', due_at=now - 2 * hour, closes_at=now - hour)
    give('Pas encore ouvert', opens_at=now + hour, due_at=now + 2 * hour)
    give('Brouillon', publish=False, due_at=now + hour)
    titles = lambda who=me: [x['title'] for x in day(who)['learning']['works']]
    assert titles() == ['En retard, encore accepté']
    runtime.assignments_commands.grant_reopen(teacher, inst.id, closed.id, student_account_id=me, until=now + hour, reason='Malade')
    assert titles() == ['Fermé', 'En retard, encore accepté']
    runtime.assignments_commands.submit(me, inst.id, late.id, text_content='Ma réponse')
    assert titles() == ['Fermé']

    classmate = member(owner, inst, CampusRole.STUDENT)
    assert day(classmate)['learning'] == {'lessons': [], 'works': [], 'exams': [], 'results': [], 'attention': []}
    runtime.campus_commands.enroll(owner, inst.id, cohort_id=cohort.id, student_account_id=classmate)
    assert titles(classmate) == ['En retard, encore accepté']  # the reopening was for one student

    book = runtime.gradebook_commands.create(teacher, inst.id, offering.id)
    exam = runtime.gradebook_commands.add_component(
        teacher, inst.id, book.id, title='Examen', kind='exam', weight_percent=100, max_score=20)
    runtime.gradebook_commands.create_exam_session(
        teacher, inst.id, book.id, exam.id, kind='regular', starts_at=now + 48 * hour, ends_at=now + 50 * hour, room='A')
    found = day()['learning']
    assert [x['title'] for x in found['lessons']] == ['En cours']
    assert [(x['title'], x['room'], x['course']) for x in found['exams']] == [('Examen', 'A', 'Cours fictif')]


def test_a_new_result_is_shown_unless_a_hold_hides_the_marks(teaching_fixture):
    owner, inst, applicant, cohort, course, offering, teacher, *_ = teaching_fixture
    runtime.academic_delivery_commands.bind_offering(owner, inst.id, offering.id, course.id)
    runtime.teaching_commands.publish_offering(teacher, inst.id, offering.id, offering.row_version)
    g = runtime.gradebook_commands
    book = g.create(teacher, inst.id, offering.id)
    exam = g.add_component(teacher, inst.id, book.id, title='Examen', kind='exam', weight_percent=100, max_score=20)
    g.open(teacher, inst.id, book.id, 1)
    g.set_mark(teacher, inst.id, book.id, exam.id, applicant.account_id, score=15)
    version = lambda: runtime.gradebook_repo.gradebook(inst.id, book.id).row_version
    g.lock(teacher, inst.id, book.id, version())
    learning = lambda: runtime.daily_work_queries.today(applicant.account_id, inst.id)['learning']
    assert learning()['results'] == []
    g.publish(teacher, inst.id, book.id, version())
    assert learning()['results'] == [{'offering_id': offering.id, 'course': 'Cours fictif', 'percent': 75.0}]
    student = runtime.student_record_repo.by_account(inst.id, applicant.account_id)
    runtime.student_hold_commands.place(owner, inst.id, student.id, 'Pièce manquante', ['marks'])
    found = learning()
    assert found['results'] == [] and found['attention'][0]['label'] == 'Pièce manquante'
    file = runtime.student_overview_queries.my_overview(applicant.account_id, inst.id)
    assert found['attention'] == file['attention']


def test_late_money_is_counted_by_age_and_never_across_currencies():
    row = lambda student, currency, day, *ages: Obj(
        student_id=student, currency=currency, oldest_on=date(2026, 9, day), by_age=ages)
    found = overdue_summary([row('a', 'CDF', 9, 0, 10, 0, 5), row('b', 'CDF', 1, 1, 0, 0, 0), row('a', 'USD', 3, 0, 0, 7, 0)])
    assert found['students'] == 2
    assert [(t['currency'], t['overdue_minor'], t['by_age']) for t in found['totals']] == [
        ('CDF', 16, [1, 10, 0, 5]), ('USD', 7, [0, 0, 7, 0])]
    assert [x['student_id'] for x in found['items']] == ['b', 'a']
    assert registrations_without_fees([('r1', 'p', 'y'), ('r2', 'p', 'y'), ('r3', 'q', 'y')], {('p', 'y')}, {'r1'}) == 1


def test_the_cash_office_s_day_follows_the_drawers():
    owner, inst, applicant, student, *_ = finance_student('dm' + uuid4().hex[:6])
    cashier, officer, teacher = (member(owner, inst, role) for role in (
        CampusRole.CASHIER, CampusRole.FINANCE_OFFICER, CampusRole.TEACHER))
    money = lambda who: runtime.daily_work_queries.today(who, inst.id).get('money')
    f = runtime.student_finance_commands
    assert money(teacher) is None
    assert set(money(cashier)) == {'overdue', 'drawer'} and money(cashier)['drawer'] is None
    f.open_cash(cashier, inst.id, 'CDF', 5000)
    f.payment(cashier, inst.id, student.id, 30000, 'CDF', 'cash', 'R1-' + uuid4().hex)
    mine = money(cashier)['drawer']
    assert (mine['currency'], mine['receipts'], mine['received_minor']) == ('CDF', 1, 30000)
    seen = money(officer)
    assert [d['cashier_id'] for d in seen['drawers']['open']] == [cashier] and seen['drawers']['gaps'] == []
    assert seen['without_fees'] == 0 and seen['draft_schedules'] == 0
    assert seen['online'] == {'without_answer': 0, 'in_disagreement': 0}
    f.close_cash(cashier, inst.id, 34000, 'Billet manquant')
    seen = money(officer)['drawers']
    assert seen['open'] == [] and [(d['variance_minor'], d['close_note']) for d in seen['gaps']] == [(-1000, 'Billet manquant')]


def test_late_fees_are_listed_with_the_student():
    owner, inst, applicant, student, registration, *_ = finance_student('dl' + uuid4().hex[:6])
    late = runtime.student_finance_commands.create_schedule(
        owner, inst.id, student.program_unit_id, registration.academic_year_id, 'Anciens frais', 'USD')
    today = datetime.now(UTC).date()
    for code, days in (('A', 10), ('B', 45), ('C', 200)):
        runtime.student_finance_commands.add_fee(owner, inst.id, late.id, code, code, 1000, due_on=today - timedelta(days=days))
    money = lambda: runtime.daily_work_queries.today(owner, inst.id)['money']
    assert money()['draft_schedules'] == 1 and money()['overdue']['students'] == 0
    runtime.student_finance_commands.publish(owner, inst.id, late.id)
    runtime.student_finance_commands.assess(owner, inst.id, late.id, student.id, registration.id)
    found = money()['overdue']
    assert found['totals'] == [{'currency': 'USD', 'overdue_minor': 3000, 'by_age': [1000, 1000, 0, 1000]}]
    assert found['items'][0]['student']['id'] == student.id
    assert found['items'][0]['oldest_on'] == today - timedelta(days=200)


def test_a_drawer_holds_more_than_twenty_one_million_francs():
    owner, inst, applicant, student, registration, *_ = finance_student('db' + uuid4().hex[:6])
    f = runtime.student_finance_commands
    big = f.create_schedule(owner, inst.id, student.program_unit_id, registration.academic_year_id, 'Grands frais', 'CDF')
    f.add_fee(owner, inst.id, big.id, 'GRAND', 'Année complète', 3_000_000_000)
    f.publish(owner, inst.id, big.id)
    f.assess(owner, inst.id, big.id, student.id, registration.id)
    f.open_cash(owner, inst.id, 'CDF', 0)
    f.payment(owner, inst.id, student.id, 3_000_000_000, 'CDF', 'cash', 'BIG-' + uuid4().hex)
    assert f.close_cash(owner, inst.id, 3_000_000_000).variance_minor == 0


def test_an_online_payment_without_answer_is_told_until_it_is_settled():
    owner, inst, applicant, student, *_ = finance_student('do' + uuid4().hex[:6])
    intent = runtime.payment_gateway_commands.initiate(
        applicant.account_id, inst.id, student.id, 1000, 'CDF', 'sandbox', '+243810000000', uuid4().hex)
    online = lambda: runtime.daily_work_queries.today(owner, inst.id)['money']['online']
    assert online() == {'without_answer': 0, 'in_disagreement': 0}
    runtime.payment_gateway_repo.save(replace(intent, expires_at=datetime.now(UTC) - timedelta(minutes=1)))
    runtime.payment_gateway_commands.reconcile(owner, inst.id, intent.id, 'succeeded')
    assert online() == {'without_answer': 1, 'in_disagreement': 1}


def test_the_dean_follows_the_courses_of_the_faculty_without_reading_a_mark(teaching_fixture):
    owner, inst, applicant, _, course, offering, teacher, _, dean, other_dean, _ = teaching_fixture
    day = lambda who: runtime.daily_work_queries.today(who, inst.id)
    empty = {'count': 0, 'items': []}
    nothing = {'without_teacher': empty, 'marks_awaited': empty, 'unwritten_lessons': empty}
    assert day(dean)['courses'] == nothing and 'courses' not in day(teacher)
    runtime.academic_delivery_commands.bind_offering(owner, inst.id, offering.id, course.id)
    runtime.teaching_commands.publish_offering(teacher, inst.id, offering.id, offering.row_version)
    now, hour = datetime.now(UTC), timedelta(hours=1)
    for days in (1, 10):  # yesterday's lesson may still be written in time
        start = now - timedelta(days=days)
        runtime.teaching_commands.add_session(
            teacher, inst.id, offering.id, title=f'J-{days}', starts_at=start, ends_at=start + hour)
    g = runtime.gradebook_commands
    book = g.create(teacher, inst.id, offering.id)
    exam = g.add_component(teacher, inst.id, book.id, title='Examen', kind='exam', weight_percent=100, max_score=20)
    g.create_exam_session(teacher, inst.id, book.id, exam.id, kind='regular',
                          starts_at=now - 75 * hour, ends_at=now - 73 * hour)
    found = day(dean)['courses']
    line = found['marks_awaited']['items'][0]
    assert line['days'] == 3 and line['offering_id'] == offering.id
    assert found['unwritten_lessons']['items'][0]['lessons'] == 1 and found['without_teacher'] == empty
    assert day(other_dean)['courses'] == nothing

    g.open(teacher, inst.id, book.id, 1)
    g.set_mark(teacher, inst.id, book.id, exam.id, applicant.account_id, score=15)
    version = lambda: runtime.gradebook_repo.gradebook(inst.id, book.id).row_version
    g.lock(teacher, inst.id, book.id, version())
    assert day(dean)['courses']['marks_awaited']['count'] == 1  # locked is not published
    g.publish(teacher, inst.id, book.id, version())
    assert day(dean)['courses']['marks_awaited'] == empty
    runtime.teaching_commands.create_offering(
        owner, inst.id, course_id=offering.course_id, cohort_id=offering.cohort_id,
        academic_period_id=offering.academic_period_id, label='Groupe B')
    assert day(dean)['courses']['without_teacher']['count'] == 1


def test_each_jury_says_what_it_waits_for(teaching_fixture):
    owner, inst, applicant, cohort, course, offering, teacher, _, dean, other_dean, _ = teaching_fixture
    student = runtime.student_record_repo.by_account(inst.id, applicant.account_id)
    j = runtime.jury_commands
    juries = lambda who: runtime.daily_work_queries.today(who, inst.id).get('juries')
    session = j.create(owner, inst.id, cohort.id, cohort.academic_period_id, student.curriculum_id, 'Jury', 0)
    step = lambda: juries(dean)[0]['step']
    assert step() == 'members' and juries(other_dean) == [] and juries(teacher) is None
    j.add_member(owner, inst.id, session.id, dean, 'president')  # a dean may sit by default
    assert step() == 'evaluate'
    j.evaluate(owner, inst.id, session.id, student.id, 'Trop tôt')
    assert step() == 'marks' and juries(dean)[0]['files_waiting'] == 1 and juries(dean)[0]['my_votes_awaited'] == 0
    exempt(student.id)
    j.evaluate(owner, inst.id, session.id, student.id, 'Résultats vérifiés')
    assert step() == 'vote' and juries(dean)[0]['my_votes_awaited'] == 1 and juries(owner)[0]['my_votes_awaited'] == 0
    j.vote(dean, inst.id, session.id, student.id, 'approve', 'Conforme')
    assert step() == 'lock' and juries(dean)[0]['my_votes_awaited'] == 0
    session = j.lock(owner, inst.id, session.id, session.row_version)
    assert step() == 'minutes'
    j.generate_minutes(dean, inst.id, session.id)
    assert step() == 'publish'
    j.publish(owner, inst.id, session.id, session.row_version)
    assert juries(dean) == []


def test_the_key_figures_never_mix_currencies_nor_years():
    assert money_overview([('CDF', 100, 40)], {'USD': 5}, {'CDF': 7}) == [
        {'currency': 'CDF', 'asked_minor': 100, 'settled_minor': 40, 'received_minor': 0, 'received_before_minor': 7},
        {'currency': 'USD', 'asked_minor': 0, 'settled_minor': 0, 'received_minor': 5, 'received_before_minor': 0}]
    sent = [Obj(id='a', campaign_id='now'), Obj(id='b', campaign_id='now'), Obj(id='c', campaign_id='old')]
    assert admissions_overview(sent, {'now'}, {'a', 'c'}) == {'received': 2, 'admitted': 1}


def test_the_rector_sees_the_whole_institution_in_figures(teaching_fixture):
    owner, inst, applicant, cohort, course, offering, teacher, _, dean, _, auditor = teaching_fixture
    rector, clerk = member(owner, inst, CampusRole.RECTOR), member(owner, inst, CampusRole.REGISTRAR)
    day = lambda who: runtime.daily_work_queries.today(who, inst.id)
    found = day(rector)['overview']
    assert found['students'] == {'active': 1, 'registered': 1, 'last_year': None}
    assert found['admissions'] == {'received': 1, 'admitted': 1}
    assert found['teaching'] == {'courses': 0, 'teachers': 0} and found['money'] == []
    assert 'overview' not in day(dean) and 'overview' not in day(teacher) and 'overview' not in day(clerk)
    runtime.academic_delivery_commands.bind_offering(owner, inst.id, offering.id, course.id)
    runtime.teaching_commands.publish_offering(teacher, inst.id, offering.id, offering.row_version)
    assert day(rector)['overview']['teaching'] == {'courses': 1, 'teachers': 1}

    student = runtime.student_record_repo.by_account(inst.id, applicant.account_id)
    registration = runtime.student_record_repo.registrations(student.id)[0]
    f = runtime.student_finance_commands
    fees = f.create_schedule(owner, inst.id, student.program_unit_id, registration.academic_year_id, 'Frais', 'CDF')
    f.add_fee(owner, inst.id, fees.id, 'MIN', 'Minerval', 100000)
    f.publish(owner, inst.id, fees.id)
    f.assess(owner, inst.id, fees.id, student.id, registration.id)
    f.open_cash(owner, inst.id, 'CDF', 0)
    kept = f.payment(owner, inst.id, student.id, 25000, 'CDF', 'cash', 'K-' + uuid4().hex)
    gone = f.payment(owner, inst.id, student.id, 10000, 'CDF', 'cash', 'G-' + uuid4().hex)
    f.refund(owner, inst.id, gone.id, 'Erreur de saisie')
    assert day(auditor)['overview']['money'] == [{
        'currency': 'CDF', 'asked_minor': 100000, 'settled_minor': kept.amount_minor,
        'received_minor': kept.amount_minor, 'received_before_minor': 0}]


def test_last_year_is_the_one_before_those_open():
    period = lambda id, start, end, active=True: Obj(
        id=id, kind='academic_year', active=active, starts_on=date(start, 9, 1), ends_on=date(end, 7, 31))
    access = CampusAccessQueries(Obj(list_periods=lambda i: periods))
    periods = [period('2024', 2024, 2025, False), period('2025', 2025, 2026), period('2026', 2026, 2027)]
    assert access.previous_year_id('i', date(2027, 1, 1)) == '2025'
    assert access.open_year_ids('i', date(2027, 1, 1)) == {'2026'}
    periods = periods[2:]
    assert access.previous_year_id('i', date(2027, 1, 1)) is None
