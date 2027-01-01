"""The jury decides, a whole promotion follows: next year, next year with debts, or the same year again."""
from datetime import timedelta
from types import SimpleNamespace as N
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.campus.domain.model import PeriodKind
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.modules.jury.domain.policies import decisions_by_semester, semesters_of_level, year_verdict
from app.modules.student_records.domain.year_moves import Destination, ensure_destination, ensure_follows_decision
from app.runtime import runtime as r
from test_resits import Year
from test_student_lists import TODAY, account

client = TestClient(app)


@pytest.fixture(autouse=True)
def signed_out():
    yield
    app.dependency_overrides.pop(current_auth, None)


def decided(*rows):
    """(moment, semesters, decision)"""
    return [(N(updated_at=at, sitting=1, semesters=semesters), N(decision=d)) for at, semesters, d in rows]


@pytest.mark.parametrize('rows,verdict', [
    ([(1, (1,), 'pass'), (2, (2,), 'pass')], 'pass'), ([(1, (1,), 'pass')], 'waiting'), ([], 'waiting'),
    ([(1, (1,), 'pass'), (2, (2,), 'deferred')], 'waiting'), ([(1, (1,), 'carry'), (2, (2,), 'pass')], 'carry'),
    ([(1, (1,), 'carry'), (2, (2,), 'retake')], 'repeat'), ([(1, (1,), 'retake'), (2, (), 'pass')], 'pass'),
    ([(2, (1,), 'retake'), (1, (), 'pass')], 'repeat')])
def test_a_year_is_the_last_word_on_each_semester(rows, verdict):
    assert year_verdict(decisions_by_semester(decided(*rows), {1, 2}), {1, 2}) == verdict


def test_a_programme_of_several_years_only_asks_for_the_semesters_of_the_level():
    course = lambda semester, level: N(semester=semester, level=level)
    assert semesters_of_level([course(1, 'BAC 1'), course(2, 'BAC 1'), course(3, 'BAC 2')], 'bac1') == {1, 2}
    assert semesters_of_level([course(1, None), course(2, None)], 'BAC1') == {1, 2}


def test_where_a_promotion_may_go():
    make = lambda level='BAC2', unit='u', starts=2, plan='p': Destination('d', 'n', level, unit, 'y', starts, plan)
    origin = make('BAC1', starts=1)
    ensure_destination(origin, make(), repeat=False)
    ensure_destination(origin, make('bac 1'), repeat=True)
    for wrong, repeat, problem in ((make(unit='v'), False, 'other_programme'), (make(starts=1), False, 'not_later'),
                                   (make(plan=None), False, 'without_programme'), (make('BAC1'), False, 'level_differs'),
                                   (make(), True, 'level_differs')):
        with pytest.raises(ValueError, match=problem):
            ensure_destination(origin, wrong, repeat=repeat)


def test_departing_from_the_jury_takes_a_reason():
    for verdict, same in (('pass', False), ('carry', False), ('repeat', True)):
        ensure_follows_decision(verdict, same, None)
    for verdict, same in (('pass', True), ('repeat', False), ('waiting', False), ('waiting', True)):
        with pytest.raises(ValueError, match='student_progression_reason_required'):
            ensure_follows_decision(verdict, same, ' ')
        ensure_follows_decision(verdict, same, 'Décision du conseil')


def after(y, codes=('C0', 'C1', 'C2')):
    """The next academic year, with the same level (same codes, new version) and the one above."""
    s, catalog = y.school, r.academic_catalog_commands
    s.next = r.campus_commands.add_period(*y.me, kind=PeriodKind.ACADEMIC_YEAR, name='Suivante',
                                          starts_on=TODAY + timedelta(days=201), ends_on=TODAY + timedelta(days=500))

    def promotion(name, level, codes, version):
        plan = catalog.create(*y.me, program_unit_id=s.unit.id, effective_academic_year_id=s.next.id, code='MED',
                              title=name, version=version)
        for code in codes:
            catalog.add_course(*y.me, plan.id, semester=1, ue_code='UE', code=code, title=f'{name} {code}', credits=5,
                               total_hours=60)
        catalog.publish(*y.me, plan.id, r.academic_catalog_repo.curriculum(s.id, plan.id).row_version)
        cohort = r.campus_commands.create_cohort(*y.me, program_unit_id=s.unit.id, academic_period_id=s.next.id,
                                                 name=name, level=level)
        catalog.bind_cohort(*y.me, plan.id, cohort.id)
        return cohort
    return promotion('BAC2', 'BAC2', ('D0', 'D1'), 2), promotion('BAC1 suivante', 'BAC1', codes, 3)


def states(student, cohort):
    reg = next(x for x in r.student_record_repo.registrations(student.id) if x.cohort_id == cohort.id)
    return {c.course_code: c.state.value for c in r.student_record_repo.course_registrations(student.id)
            if c.registration_id == reg.id}


def test_a_whole_promotion_follows_its_jury(monkeypatch):
    y = Year([(12, 14, 11), (12, 7, 11), (12, 6, 9)])
    upper, same = after(y)
    move = (*y.me, y.school.first.id, upper.id, same.id)
    lines, _ = r.year_move_queries.check(*move)
    assert [x.problem for x in lines] == ['decision_missing'] * 3
    y.jury('Session unique', debt_credits=5)
    lines, agreed = r.year_move_queries.check(*move)
    assert [(x.move, x.destination.name) for x in lines] == [
        ('advance', 'BAC2'), ('advance_with_debts', 'BAC2'), ('repeat', 'BAC1 suivante')]
    with pytest.raises(ValueError, match='year_move_changed'):
        r.year_move_commands.apply(*move, 'autre')

    usual, calls = r.student_record_repo.save_course_registrations, []

    def third_time(rows):
        calls.append(rows)
        if len(calls) == 3:
            raise RuntimeError('panne')
        return usual(rows)
    with monkeypatch.context() as broken:
        broken.setattr(r.student_record_repo, 'save_course_registrations', third_time)
        with pytest.raises(RuntimeError, match='panne'):
            r.year_move_commands.apply(*move, agreed)
    assert r.year_move_queries.check(*move) == (lines, agreed)

    assert len(r.year_move_commands.apply(*move, agreed)) == 3
    first, second, third = y.students
    for student in y.students:
        old, new = r.student_record_repo.registrations(student.id)
        assert (old.state, new.state) == ('completed', 'enrolled')
        assert r.student_record_repo.get(student.id).cohort_id == new.cohort_id
    assert states(first, upper) == {'D0': 'enrolled', 'D1': 'enrolled'}
    assert states(third, same) == {'C0': 'exempted', 'C1': 'enrolled', 'C2': 'enrolled'}
    assert [e.event_type for e in r.student_record_repo.events(third.id)][-1] == 'year_repeat'
    assert [c[0] for o in r.resit_queries.mine(second.account_id, y.school.id)['owed'] for c in o.courses] == ['Cours 1']
    assert r.year_move_queries.check(*move)[0] == ()
    with pytest.raises(ValueError, match='year_move_nobody'):
        r.year_move_commands.apply(*move, r.year_move_queries.check(*move)[1])


def test_a_repeated_year_expects_marks_only_for_what_is_left():
    y = Year([(12, 14, 11), (12, 14, 11), (12, 6, 9)])
    _, same = after(y)
    y.jury('Session unique')
    move = (*y.me, y.school.first.id, None, same.id)
    lines, agreed = r.year_move_queries.check(*move)
    assert [x.problem for x in lines] == ['destination_missing', 'destination_missing', None]
    r.year_move_commands.apply(*move, agreed)
    rows = [('Nom', 'Prénom', 'Matricule'), ('DIBALA', 'Neuf', 'D')]
    y.school.enrol(rows, cohort_id=same.id)
    plan = r.academic_catalog_access.cohort_curriculum_id(y.school.id, same.id)
    line = next(c for c in r.academic_catalog_repo.courses(plan) if c.code == 'C0')
    course = r.teaching_commands.create_course(*y.me, code='C0B', title='Cours 0')
    given = r.teaching_commands.create_offering(*y.me, course_id=course.id, cohort_id=same.id,
                                                academic_period_id=y.school.next.id, label='B')
    r.academic_delivery_commands.bind_offering(*y.me, given.id, line.id)
    g, version = r.gradebook_commands, lambda: r.gradebook_repo.gradebook(y.school.id, book.id).row_version
    book = g.create(*y.me, given.id)
    exam = g.add_component(*y.me, book.id, title='Examen', kind='exam', weight_percent=100, max_score=20)
    g.open(*y.me, book.id, version())
    listed = r.gradebook_queries.staff_detail(*y.me, given.id)['students']
    assert [s['matricule'] for s in listed] == ['D']
    g.set_mark(*y.me, book.id, exam.id, listed[0]['account_id'], score=15)
    g.lock(*y.me, book.id, version())
    assert g.publish(*y.me, book.id, version()).is_published  # the exempted student does not hold the class back


def test_a_held_student_waits_and_the_others_go():
    y = Year([(12, 14, 11)] * 3)
    upper, _ = after(y)
    y.jury('Session unique')
    r.student_hold_commands.place(*y.me, y.students[1].id, 'Livre à rendre', ['registration'])
    move = (*y.me, y.school.first.id, upper.id, None)
    lines, agreed = r.year_move_queries.check(*move)
    assert [x.problem for x in lines] == [None, 'registration_held', None]
    assert len(r.year_move_commands.apply(*move, agreed)) == 2


def test_one_student_at_a_time_needs_a_reason_to_depart_from_the_jury():
    y = Year([(12, 14, 11), (12, 14, 11), (12, 6, 9)])
    upper, same = after(y)
    y.jury('Session unique')
    third, records = y.students[2], r.student_record_commands
    reg = r.student_record_repo.registrations(third.id)[0]
    records.change_registration_state(*y.me, third.id, reg.id, reg.row_version, 'completed', 'Fin de l’année')
    with pytest.raises(ValueError, match='student_progression_reason_required'):
        records.register_academic_year(*y.me, third.id, upper.id)
    records.register_academic_year(*y.me, third.id, upper.id, 'Décision du conseil de faculté')
    history = r.student_record_repo.administrative_history(third.id)[-1]
    assert (history.action_type, history.reason) == ('academic_year_registered', 'Décision du conseil de faculté')


def test_who_may_move_a_promotion():
    y = Year([(12, 14, 11)] * 3)
    upper, _ = after(y)
    url, body = f'/v1/student-records/institutions/{y.school.id}/year-moves', {'origin_id': y.school.first.id, 'upper_id': upper.id}
    for who in (account('Autre', f'{uuid4().hex}@example.test'), y.students[0].account_id):
        app.dependency_overrides[current_auth] = lambda: AuthContext(account_id=who)
        assert client.get(f'{url}/cohorts').status_code == 403
        assert client.post(f'{url}/check', json=body).status_code == 403
        assert client.post(url, json={**body, 'agreed': 'x'}).status_code == 403
    app.dependency_overrides[current_auth] = lambda: AuthContext(account_id=y.me[0])
    assert {c['name'] for c in client.get(f'{url}/cohorts').json()} >= {'BAC2', 'BAC1 suivante'}
    y.jury('Session unique')
    checked = client.post(f'{url}/check', json=body).json()
    assert client.post(url, json={**body, 'agreed': checked['agreed']}).json() == {'moved': 3}
    assert client.post(url, json={**body, 'agreed': checked['agreed']}).status_code == 409
    app.dependency_overrides[current_auth] = lambda: AuthContext(account_id=y.me[0])
    listed = client.get(f'/v1/jury/institutions/{y.school.id}/sessions').json()
    assert (listed[0]['cohort_name'], listed[0]['year_name']) == ('BAC1 Médecine A', 'Année')


def test_open_resits_suspend_the_decision_until_the_next_jury():
    y = Year([(12, 14, 11), (12, 14, 11), (12, 6, 11)])
    upper, same = after(y)
    first = y.jury('Première session')
    move = (*y.me, y.school.first.id, upper.id, same.id)
    read = lambda: [x.move or x.problem for x in r.year_move_queries.check(*move)[0]]
    assert read() == ['advance', 'advance', 'repeat']
    r.resit_commands.open(*y.me, first.id, 'Rattrapage')
    assert read() == ['advance', 'advance', 'decision_missing']
    y.fill('Cours 1', C=12)
    assert read()[2] == 'decision_missing'
    y.jury('Deuxième session')
    assert read() == ['advance'] * 3
