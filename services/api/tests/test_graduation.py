"""The end of a programme: every year counts, the register keeps the line, the diploma follows it."""
from dataclasses import replace
from datetime import date, timedelta
from types import SimpleNamespace as N

import fitz
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.graduation.domain.completion import CourseFact, YearFacts, completion_of
from app.modules.graduation.domain.model import DegreeTerms, HonourBasis
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.modules.jury.application.contracts import honour_on
from app.modules.jury.domain.policies import ends_programme, year_result
from app.modules.official_documents.application.ports import DiplomaText
from app.modules.official_documents.infrastructure.diploma_pdf import bind_pages, render_diploma
from app.runtime import runtime as r
from test_resits import Year
from test_year_moves import after

client = TestClient(app)
TODAY = date(2027, 7, 15)
WHO = N(id='s', matricule='M', family_name='KABEYA', given_names='Jean', row_version=1, cycle=1)


@pytest.fixture(autouse=True)
def signed_out():
    yield
    app.dependency_overrides.pop(current_auth, None)


def terms(credits=180, basis='final_year', title='Licence en Biologie', on=TODAY):
    return DegreeTerms.of('bachelor', title, credits, basis, on, TODAY)


def year(verdict, *courses, average=12.0, weight=60, honour=None, scale='bien'):
    """'A+' is earned, 'A-' is not. Each course is worth 60 credits."""
    return YearFacts(verdict, tuple(CourseFact(c[:-1], c[:-1], 60, c[-1] == '+') for c in courses), average, weight, honour, scale)


def read(*years, recognised=0, **asked):
    return completion_of(WHO, years, recognised, terms(**asked), honour_on)


def test_one_good_year_is_not_a_degree():
    assert read(year('pass', 'A+')).problem == 'credits_missing'
    whole = read(year('pass', 'A+'), year('pass', 'B+'), year('pass', 'C+'))
    assert (whole.problem, whole.credits) == (None, 180)


def test_a_debt_follows_the_student_until_it_is_paid():
    left = read(year('pass', 'A+'), year('carry', 'B+', 'D-'), year('pass', 'C+'), credits=120)
    assert (left.problem, left.missing) == ('courses_missing', ('D',))
    assert read(year('pass', 'A+'), year('carry', 'B+', 'D+'), year('pass', 'C+')).problem is None


def test_a_repeated_year_counts_once_and_the_last_year_must_be_decided():
    lines = read(year('repeat', 'A+', 'B-'), year('pass', 'A+', 'B+'), credits=120)
    assert (lines.problem, lines.credits) == (None, 120)
    assert read(year('pass', 'A+'), year('waiting', 'B-')).problem == 'decision_missing'
    assert read(year('pass', 'A+'), year('repeat', 'B-')).problem == 'year_to_repeat'


def test_what_a_jury_passed_is_settled_but_credits_are_still_counted():
    accepted = read(year('pass', 'A+', 'B-'), credits=120)
    assert (accepted.missing, accepted.problem) == ((), 'credits_missing')
    assert read(year('pass', 'C+'), recognised=120).problem is None


def test_the_honour_is_that_of_the_last_year_or_of_all():
    years = (year('repeat', 'A-', average=5), year('pass', 'A+', average=16), year('pass', 'B+', average=12, honour='Assez bien'))
    last, whole = read(*years, credits=120), read(*years, credits=120, basis='programme')
    assert (last.average, last.honour) == (12, 'Assez bien')
    assert (whole.average, whole.honour) == (14, 'Bien')


def test_one_jury_keeps_its_own_honour_two_are_averaged():
    session = lambda id: N(id=id, rules=N(honours='bien'))
    outcome = lambda average, honour: N(average=average, credits_required=30, honour=honour)
    assert year_result({1: (session('x'), outcome(13, 'Choisie')), 2: (session('x'), outcome(13, 'Choisie'))}) == (13, 30, 'Choisie', 'bien')
    assert year_result({1: (session('x'), outcome(13, None)), 2: (session('y'), outcome(16, None))}) == (14.5, 60, 'Bien', 'bien')
    assert year_result({}) == (None, 0, None, None)


def test_only_the_last_level_ends_a_programme():
    plan = [N(semester=1, level='BAC1'), N(semester=2, level='BAC1'), N(semester=3, level='BAC2')]
    assert not ends_programme(plan, 'bac 1') and ends_programme(plan, 'BAC2') and not ends_programme([], 'BAC2')


@pytest.mark.parametrize('wrong,problem', [
    ({'title': ' a '}, 'title_required'), ({'credits': 0}, 'credits_invalid'), ({'credits': float('nan')}, 'credits_invalid'),
    ({'on': TODAY + timedelta(days=1)}, 'date_in_future')])
def test_what_an_institution_may_not_grant(wrong, problem):
    with pytest.raises(ValueError, match=problem):
        terms(**wrong)


def words(pdf):
    return ' '.join(' '.join(p.get_text() for p in fitz.open(stream=pdf)).split())


def test_a_diploma_never_cuts_a_name():
    long = 'Marie Antoinette Bénédicte ' * 5 + 'KABONGO WA KABONGO'
    text = DiplomaText('Institut supérieur des techniques médicales de Lubumbashi', long, '2004-03-01', 'M-1',
                       'Licence en sciences biomédicales, orientation biologie clinique et santé publique', 'Bien',
                       date(2027, 7, 1), '2027/0001', 'EDN-1', '/v1/x')
    pdf = render_diploma(text)
    assert all(w in words(pdf) for w in (long, text.title, '« Bien »', '1er mars 2004', '1er juillet 2027', '2027/0001'))
    assert len(fitz.open(stream=pdf)) == 1
    both = bind_pages((pdf, render_diploma(replace(text, honour=None, birth_date=None))))
    assert len(fitz.open(stream=both)) == 2


class Ending:
    """Three students; the second fails one course."""
    def __init__(self, marks=((12, 14, 11), (12, 6, 11), (15, 14, 16)), **rules):
        self.y = Year(list(marks))
        self.y.jury('Session unique', honours='bien', **rules)
        self.me, self.cohort = self.y.me, self.y.school.first.id

    def ask(self, **changed):
        return {'cohort_id': self.cohort, 'grade': 'other', 'title': 'Graduat en Médecine', 'required_credits': 15,
                'honour_basis': 'final_year', 'conferred_on': r.graduation_commands.now().date(), **changed}

    def check(self, **changed):
        return r.graduation_queries.check(*self.me, **self.ask(**changed))

    def confer(self, **changed):
        lines, agreed = self.check(**changed)
        return r.graduation_commands.confer(*self.me, **self.ask(**changed), agreed=agreed)


def test_from_the_jury_to_the_diploma_and_back():
    e = Ending()
    lines, agreed = e.check()
    assert [(x.matricule, x.problem, x.honour) for x in lines] == [
        ('A', None, 'Assez bien'), ('B', 'year_to_repeat', None), ('C', None, 'Bien')]
    with pytest.raises(ValueError, match='graduation_changed'):
        r.graduation_commands.confer(*e.me, **e.ask(title='Autre titre'), agreed=agreed)
    first, second = e.confer()
    today = first.conferred_on.year
    assert [a.register_number for a in (first, second)] == [f'{today}/0001', f'{today}/0002']
    one, other, _ = e.y.students
    assert r.student_record_repo.get(one.id).state == 'graduated'
    assert r.student_record_repo.get(other.id).state == 'active'
    assert r.student_record_repo.registrations(one.id)[-1].state == 'completed'
    assert r.student_record_repo.events(one.id)[-1].event_type == 'graduated'
    with pytest.raises(ValueError, match='graduation_nobody'):
        e.confer()
    assert r.graduation_queries.cohorts(*e.me)[0]['last_title'] == 'Graduat en Médecine'

    documents, ids = r.official_documents_commands, [first.id, second.id]
    r.student_hold_commands.place(*e.me, second.student_id, 'Livre à rendre', ['diploma'])
    prepared, held = documents.prepare_diplomas(*e.me, ids)
    assert ([d.award_id for d in prepared], held) == ([first.id], [second.id])
    assert documents.prepare_diplomas(*e.me, ids) == ([], [second.id])
    assert 'Graduat en Médecine' in words(r.official_documents_queries.diplomas_to_print(*e.me, ids))
    mine, = r.graduation_queries.mine(one.account_id, e.me[1])
    assert mine['diploma_id'] == prepared[0].id
    assert r.official_documents_queries.get(one.account_id, e.me[1], prepared[0].id).is_issued
    assert r.graduation_queries.mine(other.account_id, e.me[1]) == []

    gone = r.graduation_commands.withdraw(*e.me, first.id, 'Erreur sur la personne')
    assert gone.state == 'withdrawn' and not r.official_documents_queries.get(*e.me, prepared[0].id).is_issued
    assert r.student_record_repo.get(one.id).state == 'active' and r.graduation_queries.mine(one.account_id, e.me[1]) == []
    with pytest.raises(ValueError, match='award_not_active'):
        r.graduation_commands.withdraw(*e.me, first.id, 'Encore une fois')
    again, = e.confer()
    assert again.register_number == f'{today}/0003'  # a number is never given twice
    assert [x['award'].state.value for x in r.graduation_queries.register(*e.me)] == ['conferred', 'conferred', 'withdrawn']


def test_everybody_or_nobody(monkeypatch):
    e = Ending()
    usual, calls = r.student_record_repo.save, []

    def second_time(*args):
        calls.append(args)
        if len(calls) == 2:
            raise RuntimeError('panne')
        return usual(*args)
    with monkeypatch.context() as broken:
        broken.setattr(r.student_record_repo, 'save', second_time)
        with pytest.raises(RuntimeError, match='panne'):
            e.confer()
    assert r.graduation_queries.register(*e.me) == []
    assert all(r.student_record_repo.get(s.id).state == 'active' for s in e.y.students)
    assert [a.register_rank for a in e.confer()] == [1, 2]


def test_earlier_years_made_elsewhere_are_recognised_in_writing():
    e = Ending()
    assert [x.problem for x in e.check(required_credits=180)[0]] == ['credits_missing', 'year_to_repeat', 'credits_missing']
    chosen = [e.y.students[0].id, e.y.students[2].id]
    with pytest.raises(ValueError, match='reason_required'):
        r.graduation_commands.recognise(*e.me, e.cohort, chosen, 165, ' ')
    with pytest.raises(ValueError, match='student_not_found'):
        r.graduation_commands.recognise(*e.me, e.cohort, ['ailleurs'], 165, 'Relevés vérifiés')
    assert r.graduation_commands.recognise(*e.me, e.cohort, chosen, 165, 'Relevés de L1 et L2 vérifiés') == 2
    lines = e.check(required_credits=180)[0]
    assert [(x.problem, x.recognised) for x in lines] == [(None, 165), ('year_to_repeat', 0), (None, 165)]
    r.graduation_commands.recognise(*e.me, e.cohort, chosen[:1], 0, 'Relevé faux')
    assert e.check(required_credits=180)[0][0].problem == 'credits_missing'


def test_the_desk_gives_no_diploma_after_a_single_year():
    e = Ending()
    student, desk = e.y.students[0], r.service_desk_commands
    ask = desk.create(student.account_id, e.me[1], student.id, 'diploma', 'Mon diplôme', '')
    desk.transition(*e.me, ask.id, 'in_review', 1)
    desk.transition(*e.me, ask.id, 'approved', 2)
    with pytest.raises(ValueError, match='degree_required'):
        r.official_documents_commands.issue(*e.me, ask.id, 'Diplôme officiel')
    award = e.confer()[0]
    doc, _ = r.official_documents_commands.issue(*e.me, ask.id, 'Diplôme officiel')
    assert (doc.award_id, doc.title) == (award.id, 'Graduat en Médecine')


def test_a_state_chosen_by_hand_never_makes_a_graduate():
    e = Ending()
    student = r.student_record_repo.get(e.y.students[0].id)
    assert 'graduated' not in student.allowed_transitions()
    with pytest.raises(ValueError, match='invalid_state_transition'):
        r.student_record_commands.change_state(*e.me, student.id, student.row_version, 'graduated')


def test_graduates_do_not_move_to_a_next_year():
    e = Ending()
    upper, same = after(e.y)
    e.confer()
    lines, _ = r.year_move_queries.check(*e.me, e.cohort, upper.id, same.id)
    assert [x.matricule for x in lines] == ['B']


def test_over_http_and_only_for_those_allowed():
    e = Ending()
    base = f'/v1/graduation/institutions/{e.me[1]}'
    student = e.y.students[0].account_id
    sign = lambda who: app.dependency_overrides.update({current_auth: lambda: AuthContext(account_id=who)})
    sign(student)
    body = {**e.ask(), 'conferred_on': e.ask()['conferred_on'].isoformat()}
    assert client.get(f'{base}/cohorts').status_code == 403
    assert client.post(f'{base}/check', json=body).status_code == 403
    sign(e.me[0])
    found = client.get(f'{base}/cohorts').json()
    assert found['usual_credits']['bachelor'] == 180 and found['cohorts'][0]['programme'] == 'Médecine'
    seen = client.post(f'{base}/check', json=body).json()
    assert client.post(f'{base}/awards', json={**body, 'agreed': 'autre'}).status_code == 409
    assert client.post(f'{base}/awards', json={**body, 'agreed': seen['agreed']}).json() == {'conferred': 2}
    register = client.get(f'{base}/awards').json()
    documents = f'/v1/official-documents/institutions/{e.me[1]}/diplomas'
    ids = {'award_ids': [x['id'] for x in register]}
    assert client.post(f'{documents}/print', json=ids).status_code == 400
    assert client.post(documents, json=ids).json() == {'prepared': 2, 'held': []}
    assert client.post(f'{documents}/print', json=ids).content.startswith(b'%PDF-')
    sign(student)
    assert client.post(f'{documents}/print', json=ids).status_code == 403
    assert client.post(f"{base}/awards/{register[0]['id']}/withdraw", json={'reason': 'Non'}).status_code == 403
    assert len(client.get(f'{base}/mine').json()) == 1
