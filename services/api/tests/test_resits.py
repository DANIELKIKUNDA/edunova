"""From a first jury to the resits, the second jury, then the credits still owed."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as N
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.modules.jury.domain.lmd import LmdRules, course_mark, failed_courses, transcript
from app.modules.jury.domain.policies import known_at, latest_decisions
from app.modules.resits.domain.model import KeptMark, ResitEntry, ResitSession
from app.modules.resits.domain.policies import latest_sitting
from app.runtime import runtime as r
from test_student_lists import School, account

client = TestClient(app)
NOW = datetime(2027, 7, 1, tzinfo=UTC)
ROWS = [('Nom', 'Prénom', 'Matricule'), ('AMANI', 'Un', 'A'), ('BANZA', 'Deux', 'B'), ('CIBOLA', 'Trois', 'C')]


@pytest.fixture(autouse=True)
def signed_out():
    yield
    app.dependency_overrides.pop(current_auth, None)


def session(kept='best', semesters=(1,), sitting=2):
    return ResitSession('s', 'i', 'j', 'c', 'y', semesters, 'n', sitting, 10.0, KeptMark(kept), 'a', NOW)


def entry(first, obtained=None, absent=False):
    return ResitEntry('e', 'c', 's', 'a', 'r', first, obtained, absent, None, 1, NOW)


@pytest.mark.parametrize('kept,first,obtained,retained', [
    ('best', 7, 12, 12), ('best', 9, 5, 9), ('last', 9, 5, 5), ('last', 7, 12, 12), ('capped', 7, 15, 10), ('capped', 8, 6, 8)])
def test_the_institution_chooses_the_mark_it_keeps(kept, first, obtained, retained):
    assert session(kept).retained(entry(first, obtained)) == retained
    assert session(kept).retained(entry(first, absent=True)) == first


@pytest.mark.parametrize('obtained,absent,problem', [
    (21, False, 'resit_invalid_mark'), (-1, False, 'resit_invalid_mark'), (float('nan'), False, 'resit_invalid_mark'),
    (None, False, 'resit_mark_or_absence'), (12, True, 'resit_mark_or_absence')])
def test_a_mark_that_cannot_be(obtained, absent, problem):
    with pytest.raises(ValueError, match=problem):
        entry(8).marked(1, obtained, absent, 'a', NOW)


def judged(*marks, debt=0, minimum=15, **rules):
    rules = LmdRules(debt_credits=debt, **rules)
    return rules, transcript(rules, [course_mark(rules, code=str(n), title=str(n), semester=1, unit=u, credits=5,
                                                 state='failed' if m < 10 else 'validated', percent=m * 5)
                                     for n, (u, m) in enumerate(marks)], minimum)


def test_a_compensated_course_is_not_taken_again():
    rules, t = judged(('A', 8), ('A', 13), ('B', 4), compensate_in_semester=False)
    assert [c.title for c in failed_courses(rules, t)] == ['2'] and t.decision == 'retake'


def test_debts_let_a_student_move_on_within_the_limit_only():
    marks = ('A', 12), ('B', 12), ('C', 4)
    decide = lambda debt: judged(*marks, debt=debt, compensate_in_semester=False)[1].decision
    assert (decide(0), decide(4), decide(5)) == ('retake', 'retake', 'carry')
    assert judged(*marks, debt=5, compensate_in_semester=False, honours='bien')[1].honour is None
    with pytest.raises(ValueError, match='jury_invalid_debt'):
        LmdRules(debt_credits=61)


def test_each_jury_keeps_the_marks_of_its_own_sitting():
    first, second = (N(course_registration_id='r', attempt=n) for n in (1, 2))
    assert known_at([second, first], 1) == {'r': first}
    assert known_at([first, second], 5) == known_at([first, second], None) == {'r': second}
    assert latest_sitting([session(semesters=(1,)), session(semesters=(2,), sitting=3)], (1,)) == 2
    assert latest_sitting([session(semesters=(1,))], (2,)) == 1 and latest_sitting([session()], ()) == 2


def test_the_last_decision_replaces_the_former():
    s = lambda sitting: N(sitting=sitting, updated_at=NOW, cohort_id='c', academic_year_id='y', rules=N(semesters=(1,)))
    o = lambda d: N(decision=d)
    assert latest_decisions([(s(2), o('pass')), (s(1), o('retake'))])[0][1].decision == 'pass'


class Year:
    """Three students and three courses of 5 credits, with marks published by their teacher."""

    def __init__(self, marks):
        self.school = s = School()
        self.me = s.owner, s.id
        s.enrol(ROWS, cohort_id=s.first.id)
        self.students = sorted(s.students(), key=lambda x: x.matricule)
        self.plan = self.students[0].curriculum_id
        for n, line in enumerate(r.academic_catalog_repo.courses(self.plan)):
            course = r.teaching_commands.create_course(*self.me, code=f'C{n}', title=f'Cours {n}')
            given = r.teaching_commands.create_offering(*self.me, course_id=course.id, cohort_id=s.first.id,
                                                        academic_period_id=s.year.id, label='A')
            r.academic_delivery_commands.bind_offering(*self.me, given.id, line.id)
            g, version = r.gradebook_commands, lambda: r.gradebook_repo.gradebook(s.id, book.id).row_version
            book = g.create(*self.me, given.id)
            exam = g.add_component(*self.me, book.id, title='Examen', kind='exam', weight_percent=100, max_score=20)
            g.open(*self.me, book.id, version())
            for student, row in zip(self.students, marks, strict=True):
                g.set_mark(*self.me, book.id, exam.id, student.account_id, score=row[n])
            g.lock(*self.me, book.id, version())
            g.publish(*self.me, book.id, version())

    def jury(self, name, publish=True, **rules):
        j = r.jury_commands
        x = j.create(*self.me, self.school.first.id, self.school.year.id, self.plan, name, 15, rules={
            'semesters': (1,), 'compensate_in_semester': False, 'compensate_in_unit': False, **rules})
        j.add_member(*self.me, x.id, self.me[0], 'president')
        j.evaluate_all(*self.me, x.id, 'Cotes officielles')
        if publish:
            j.adopt_all(*self.me, x.id, 'Conforme')
            j.lock(*self.me, x.id, x.row_version)
            j.generate_minutes(*self.me, x.id)
            j.publish(*self.me, x.id, x.row_version + 1)
        return x

    def decisions(self, x):
        found = {o.student_id: o for o in r.jury_queries.outcomes(*self.me, x.id)}
        return [found[s.id].decision.value if s.id in found else None for s in self.students]

    def sheets(self):
        return {c['course'].title: c['course'] for s in r.resit_queries.sessions(*self.me) for c in s['courses']}

    def fill(self, title, **marks):
        """A=12 is a mark, A=None an absence; then the sheet is published."""
        course = next(c['course'] for s in r.resit_queries.sessions(*self.me) for c in s['courses']
                      if c['course'].title == title and not c['course'].is_published)
        for line in r.resit_queries.sheet(*self.me, course.id)['lines']:
            mark = marks.pop(line['matricule'])
            r.resit_commands.mark(*self.me, course.id, line['entry'].id, 1, mark, mark is None)
        assert not marks
        return r.resit_commands.publish(*self.me, course.id, course.row_version)


MARKS = [(12, 14, 11), (12, 7, 11), (8, 6, 9)]


def test_the_whole_way_from_the_first_jury_to_the_debts():
    y = Year(MARKS)
    first = y.jury('Première session')
    assert y.decisions(first) == ['pass', 'retake', 'retake']
    before = r.jury_queries.grid(*y.me, first.id)['students']
    shown = r.jury_queries.board(*y.me, first.id)
    assert shown['resits_ready'] is True
    board = {s['matricule']: s['again'] for s in shown['students']}
    assert board == {'A': [], 'B': ['Cours 1'], 'C': ['Cours 0', 'Cours 1', 'Cours 2']}

    opened = r.resit_commands.open(*y.me, first.id, 'Rattrapage')
    assert r.jury_queries.board(*y.me, first.id)['resits_ready'] is False
    assert opened.sitting == 2 and sorted(y.sheets()) == ['Cours 0', 'Cours 1', 'Cours 2']
    with pytest.raises(ValueError, match='resit_session_exists'):
        r.resit_commands.open(*y.me, first.id, 'Encore')

    early = y.jury('Deuxième session', publish=False, debt_credits=5)
    assert early.sitting == 2 and y.decisions(early) == [None, 'deferred', 'deferred']
    y.fill('Cours 1', B=13, C=5)
    y.fill('Cours 0', C=11)
    y.fill('Cours 2', C=12)
    r.jury_commands.evaluate_all(*y.me, early.id, 'Cotes de rattrapage')
    assert y.decisions(early) == [None, 'pass', 'carry']
    r.jury_commands.adopt_all(*y.me, early.id, 'Conforme')
    r.jury_commands.lock(*y.me, early.id, early.row_version)
    r.jury_commands.generate_minutes(*y.me, early.id)
    r.jury_commands.publish(*y.me, early.id, early.row_version + 1)

    # The first decision still stands on the marks of the first session.
    assert r.jury_queries.grid(*y.me, first.id)['students'] == before
    for x in (first, early):
        assert r.jury_queries.document(*y.me, x.id, 'palmares').startswith(b'%PDF')

    third = y.students[2]
    owed = r.resit_queries.mine(third.account_id, y.school.id)['owed']
    assert [(o.decision, [c[0] for c in o.courses]) for o in owed] == [('carry', ['Cours 1'])]
    assert not r.resit_queries.mine(y.students[1].account_id, y.school.id)['owed']
    marks = {x.attempt: (x.obtained_percent, x.percent) for x in r.academic_delivery_repo.attempts(y.school.id, third.id)
             if x.course_registration_id == r.resit_repo.of_student(third.id)[1][2].course_registration_id}
    assert marks == {1: (None, 30), 2: (25, 30)}  # the better of the two is kept

    # The debt is settled later, from the last jury, without judging the year again.
    r.resit_commands.open(*y.me, early.id, 'Validation des crédits')
    y.fill('Cours 1', C=10)
    assert not r.resit_queries.mine(third.account_id, y.school.id)['owed']
    assert all(c.state == 'validated' for c in r.student_record_repo.course_registrations(third.id))


def test_resits_wait_for_an_official_decision_and_for_someone_to_sit():
    y = Year(MARKS)
    draft = y.jury('Brouillon', publish=False)
    with pytest.raises(ValueError, match='jury_session_not_published'):
        r.resit_commands.open(*y.me, draft.id, 'Rattrapage')
    good = Year([(12, 12, 12)] * 3)
    with pytest.raises(ValueError, match='resit_nobody'):
        r.resit_commands.open(*good.me, good.jury('Session').id, 'Rattrapage')


def test_a_sheet_is_published_complete_once_and_entirely(monkeypatch):
    y = Year(MARKS)
    r.resit_commands.open(*y.me, y.jury('Première session').id, 'Rattrapage')
    course = y.sheets()['Cours 1']
    lines = r.resit_queries.sheet(*y.me, course.id)['lines']
    r.resit_commands.mark(*y.me, course.id, lines[0]['entry'].id, 1, 12)
    with pytest.raises(ValueError, match='resit_concurrent_modification'):
        r.resit_commands.mark(*y.me, course.id, lines[0]['entry'].id, 1, 3)
    with pytest.raises(ValueError, match='resit_marks_missing'):
        r.resit_commands.publish(*y.me, course.id, 1)
    r.resit_commands.mark(*y.me, course.id, lines[1]['entry'].id, 1, None, True)

    usual, calls = r.academic_delivery_repo.save_published_result, []

    def second_time(x):
        calls.append(x)
        if len(calls) == 2:
            raise RuntimeError('panne')
        return usual(x)
    with monkeypatch.context() as broken:
        broken.setattr(r.academic_delivery_repo, 'save_published_result', second_time)
        with pytest.raises(RuntimeError, match='panne'):
            r.resit_commands.publish(*y.me, course.id, 1)
    assert not y.sheets()['Cours 1'].is_published
    assert all(x.attempt == 1 for s in y.students for x in r.academic_delivery_repo.attempts(y.school.id, s.id))

    r.resit_commands.publish(*y.me, course.id, 1)
    for action in (lambda: r.resit_commands.publish(*y.me, course.id, 2),
                   lambda: r.resit_commands.mark(*y.me, course.id, lines[0]['entry'].id, 2, 20),
                   lambda: r.resit_commands.plan(*y.me, course.id, 2, NOW)):
        with pytest.raises(ValueError, match='resit_course_published'):
            action()


def test_who_sees_and_does_what():
    y = Year(MARKS)
    first = y.jury('Première session')
    url = f'/v1/resits/institutions/{y.school.id}'
    as_ = lambda who: app.dependency_overrides.update({current_auth: lambda: AuthContext(account_id=who)})
    student, stranger = y.students[1].account_id, account('Autre', f'{uuid4().hex}@example.test')
    for who in (student, stranger):
        as_(who)
        assert client.post(f'{url}/sessions', json={'jury_session_id': first.id, 'name': 'x'}).status_code == 403
    as_(y.me[0])
    assert client.post(f'{url}/sessions', json={'jury_session_id': first.id, 'name': 'Rattrapage'}).json()['sitting'] == 2
    course = y.sheets()['Cours 1']
    sheet = client.get(f'{url}/courses/{course.id}').json()
    assert [x['name'] for x in sheet['lines']] == ['Deux BANZA', 'Trois CIBOLA'] and sheet['may']['publish']
    when = (datetime.now(UTC) + timedelta(days=9)).isoformat()
    assert client.post(f'{url}/courses/{course.id}/plan', json={
        'expected_version': 1, 'starts_at': when, 'room': 'Auditoire A'}).json()['room'] == 'Auditoire A'
    line = sheet['lines'][0]['entry']
    assert client.put(f'{url}/courses/{course.id}/entries/{line["id"]}', json={
        'expected_version': 1, 'obtained': 17}).json()['obtained'] == 17

    as_(student)
    assert client.get(f'{url}/sessions').json() == []
    assert client.get(f'{url}/courses/{course.id}').status_code == 403
    mine = client.get(f'{url}/mine').json()
    assert mine['resits'][0]['room'] == 'Auditoire A' and mine['resits'][0]['obtained'] is None
    assert '17' not in str({k: v for k, v in mine['resits'][0].items() if k != 'starts_at'})
    assert mine['owed'][0]['courses'] == [['Cours 1', 5, 7]]
    as_(stranger)
    for path in ('sessions', 'mine', f'courses/{course.id}'):
        assert client.get(f'{url}/{path}').status_code == 403
    other = School()
    as_(other.owner)
    assert client.get(f'/v1/resits/institutions/{other.id}/courses/{course.id}').status_code == 422


def test_a_teacher_fills_only_the_sheets_of_their_own_courses():
    from app.modules.campus.domain.model import CampusRole
    y = Year(MARKS)
    r.resit_commands.open(*y.me, y.jury('Première session').id, 'Rattrapage')
    teacher = account('Enseignant', f'{uuid4().hex}@example.test')
    r.campus_commands.invite_member(y.me[0], y.school.id, account_id=teacher, role=CampusRole.TEACHER)
    r.campus_commands.accept_invitation(teacher, y.school.id)
    mine, other = y.sheets()['Cours 0'], y.sheets()['Cours 1']
    r.teaching_commands.assign_teacher(*y.me, mine.offering_id, teacher_account_id=teacher)
    seen = r.resit_queries.sessions(teacher, y.school.id)
    assert [c['course'].title for c in seen[0]['courses']] == ['Cours 0']
    line = r.resit_queries.sheet(teacher, y.school.id, mine.id)['lines'][0]['entry']
    r.resit_commands.mark(teacher, y.school.id, mine.id, line.id, 1, 14)
    with pytest.raises(PermissionError):
        r.resit_queries.sheet(teacher, y.school.id, other.id)
    with pytest.raises(PermissionError):
        r.resit_commands.publish(teacher, y.school.id, other.id, 1)
