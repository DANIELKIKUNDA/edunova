"""A promotion enters from the list its institution already keeps: checked first, then all at once."""
from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from app.main import app
from app.modules.campus.domain.model import PeriodKind, UnitKind
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.modules.identity.application.inputs import RegisterInput
from app.modules.student_records.domain.student_lists import LineState, Person, Place, judge, read_list
from app.runtime import runtime
from app.shared.domain.spreadsheets import plain

client = TestClient(app)
V1 = '/v1/student-records'
TODAY = datetime.now(UTC).date()
ROOM = Place('c1', 'Médecine BAC1', 'BAC1', 'u', 'y', 'plan')


@pytest.fixture(autouse=True)
def signed_out():
    yield
    app.dependency_overrides.pop(current_auth, None)


def account(name, email):
    return runtime.identity_commands.register(RegisterInput(display_name=name, password='Mot-de-passe-1', email=email))[0].id


class School:
    def __init__(self):
        key = uuid4().hex[:8]
        self.owner = account('Responsable', f'list-{key}@example.test')
        campus, catalog = runtime.campus_commands, runtime.academic_catalog_commands
        self.id = campus.create_institution(self.owner, name='Institut', slug=f'lst{key}').id
        faculty = campus.add_unit(self.owner, self.id, kind=UnitKind.FACULTY, name='Santé', code='S')
        self.unit = campus.add_unit(self.owner, self.id, kind=UnitKind.PROGRAM, name='Médecine', code='M', parent_id=faculty.id)
        self.year = campus.add_period(self.owner, self.id, kind=PeriodKind.ACADEMIC_YEAR, name='Année',
                                      starts_on=TODAY - timedelta(days=90), ends_on=TODAY + timedelta(days=200))
        plan = catalog.create(self.owner, self.id, program_unit_id=self.unit.id, effective_academic_year_id=self.year.id,
                              code='MED', title='Médecine')
        for n in range(3):
            catalog.add_course(self.owner, self.id, plan.id, semester=1, ue_code='UE', code=f'C{n}', title=f'Cours {n}',
                               credits=5, total_hours=60)
        catalog.publish(self.owner, self.id, plan.id, runtime.academic_catalog_repo.curriculum(self.id, plan.id).row_version)
        self.first = self.cohort('BAC1 Médecine A')
        catalog.bind_cohort(self.owner, self.id, plan.id, self.first.id)

    def cohort(self, name):
        return runtime.campus_commands.create_cohort(self.owner, self.id, program_unit_id=self.unit.id,
                                                     academic_period_id=self.year.id, name=name, level='BAC1')

    def post(self, path, rows=None, actor=None, content=None, name='liste.xlsx', **fields):
        app.dependency_overrides[current_auth] = lambda: AuthContext(account_id=actor or self.owner)
        return client.post(f'{V1}/institutions/{self.id}/{path}', data=fields,
                           files={'file': (name, content if content is not None else excel(rows))})

    def check(self, rows, **more):
        return self.post('student-lists/check', rows, **more)

    def enrol(self, rows, **more):
        checked = self.check(rows, **{k: v for k, v in more.items() if k != 'leave_out_wrong'}).json()
        return self.post('student-lists', rows, agreed=checked['agreed'], **more)

    def students(self):
        return runtime.student_record_repo.list_by_institution(self.id)


def excel(rows):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    output = BytesIO()
    book.save(output)
    return output.getvalue()


def states(answer):
    assert answer.status_code == 200, answer.text
    return [x['state'] for x in answer.json()['lines']]


LIST = [('INSTITUT SUPÉRIEUR', None, None), (), ('N°', 'NOM', 'Post-nom', 'Prénom', 'Sexe', 'Né(e) le', 'Téléphone'),
        (1, 'KABEYA', 'Ilunga', 'Jean', 'M', datetime(2004, 3, 25), 970123456.0),
        (2, 'MWAMBA', 'Banza', 'Rose', 'F', '02/11/2005', None)]


def read(rows, students=(), places=(ROOM,), chosen='c1'):
    return judge(read_list(rows, date(2027, 1, 1)), places, chosen, students).lines


class Enrolled:
    def __init__(self, family, given, matricule, birth=None, cohort='c1', state='active'):
        self.family_name, self.given_names, self.matricule = family, given, matricule
        self.birth_date, self.cohort_id, self.state = birth, cohort, state


def test_the_list_is_read_as_schools_write_it():
    listed = read_list(LIST, date(2027, 1, 1))
    assert listed.lines[0].number == 4
    assert listed.lines[0].person == Person('KABEYA', 'Ilunga Jean', None, '2004-03-25', '970123456', None)
    assert listed.lines[1].person.birth_date == '2005-11-02'
    assert listed.unused == ('Sexe',)
    assert plain('  Né(e)  LE ') == 'ne e le'


@pytest.mark.parametrize('title', ['Nom', 'Noms', 'Nom, postnom et prénom'])
def test_one_column_may_hold_the_whole_name(title):
    person = read([(title,), ('KABEYA ILUNGA Jean',)])[0].person
    assert (person.family_name, person.given_names) == ('KABEYA', 'ILUNGA Jean')


@pytest.mark.parametrize('rows,refusal', [
    ([('a', 'b'), ('c', 'd')], 'student_list_names_missing'),
    ([('Nom', 'Prénom')], 'spreadsheet_empty'),
    ([('Nom', 'Prénom', 'Nom')], 'student_list_column_twice'),
    ([('Nom', 'Prénom')] + [('A', str(n)) for n in range(1001)], 'student_list_too_long'),
])
def test_a_list_that_cannot_be_read_says_why(rows, refusal):
    with pytest.raises(ValueError, match=refusal):
        read_list(rows, date(2027, 1, 1))


def test_every_problem_of_a_line_is_given_at_once():
    rows = [('Nom', 'Prénom', 'Date de naissance', 'Téléphone', 'E-mail', 'Promotion'),
            ('KABEYA', '', '31/02/2004', '12', 'pas-une-adresse', 'L9'), ('MBAYO', 'Luc', '01/01/2026', '', '', 'bac1')]
    first, second = read(rows, chosen=None)
    assert first.problems == ('name_incomplete', 'birth_date_invalid', 'phone_invalid', 'email_invalid', 'promotion_unknown')
    assert second.problems == ('birth_date_invalid',)


def test_a_promotion_is_found_by_its_name_then_by_its_level():
    other = Place('c2', 'Droit BAC1', 'BAC1', 'v', 'y', 'plan')
    closed = Place('c3', 'Ancienne', 'BAC2', 'u', 'x', 'plan', 'promotion_year_closed')
    rows = [('Nom', 'Prénom', 'Promotion'), ('A', 'B', 'DROIT bac1'), ('C', 'D', 'BAC1'), ('E', 'F', 'Ancienne'), ('G', 'H', '')]
    lines = read(rows, places=(ROOM, other, closed), chosen=None)
    assert lines[0].place == other
    assert [x.problems for x in lines[1:]] == [('promotion_ambiguous',), ('promotion_year_closed',), ('promotion_missing',)]


def test_who_is_already_there():
    there = (Enrolled('Kabeya', 'Jean Ilunga', 'M-1'), Enrolled('Mbayo', 'Luc', 'M-2', '2004-01-01'))
    titles = ('Nom', 'Prénom', 'Matricule', 'Date de naissance')
    same, other_order, homonym, taken, twin = read([
        titles, ('KABEYA', 'Ilunga Jean', 'm-1', ''), ('Mbayo', 'Luc', '', '2004-01-01'), ('Mbayo', 'Luc', '', '2005-06-01'),
        ('Autre', 'Nom', 'M-2', ''), ('Jean Ilunga', 'Kabeya', 'M-9', '')], there)
    assert (same.state, same.matricule) == (LineState.KNOWN, 'M-1')
    assert other_order.state == LineState.KNOWN
    assert homonym.state == LineState.NEW  # not born the same day
    assert taken.problems == ('matricule_of_someone_else',)
    assert twin.problems == ('looks_enrolled',)


def test_the_same_person_twice_in_the_list():
    lines = read([('Nom', 'Prénom', 'Matricule'), ('A', 'B', ''), ('B', 'A', ''), ('C', 'D', 'X1'), ('E', 'F', 'x1')])
    assert [x.problems for x in lines] == [('person_twice',)] * 2 + [('matricule_twice',)] * 2


def test_checking_writes_nothing_and_enrolling_gives_complete_records():
    school = School()
    checked = school.check(LIST, cohort_id=school.first.id)
    assert states(checked) == ['new', 'new'] and not school.students()
    done = school.enrol(LIST, cohort_id=school.first.id)
    assert done.json() == {'enrolled': 2, 'cohort_ids': [school.first.id]}
    jean = school.students()[0]
    assert jean.matricule.endswith('-000001') and jean.admission_review_id is None
    dossier = runtime.student_record_queries.dossier(school.owner, school.id, jean.id)
    assert dossier['awaits_owner'] and len(dossier['courses']) == 3 and len(dossier['registrations']) == 1
    assert runtime.campus_access.cohort_student_ids(school.first.id) and dossier['events'][0].event_type == 'listed'


def test_the_same_list_again_changes_nothing():
    school = School()
    school.enrol(LIST, cohort_id=school.first.id)
    assert states(school.check(LIST, cohort_id=school.first.id)) == ['known', 'known']
    assert school.enrol(LIST, cohort_id=school.first.id).json()['detail'] == 'student_list_nobody_new'
    assert len(school.students()) == 2
    more = [*LIST, (3, 'NGALULA', '', 'Esther')]
    assert school.enrol(more, cohort_id=school.first.id).json()['enrolled'] == 1


def test_a_wrong_line_stops_everything_unless_it_is_left_out():
    school = School()
    rows = [('Nom', 'Prénom', 'E-mail'), ('A', 'B', ''), ('C', 'D', 'faux')]
    assert school.enrol(rows, cohort_id=school.first.id).json()['detail'] == 'student_list_to_correct'
    assert not school.students()
    assert school.enrol(rows, cohort_id=school.first.id, leave_out_wrong=True).json()['enrolled'] == 1


def test_a_failure_halfway_leaves_nobody(monkeypatch):
    school, usual, calls = School(), runtime.student_record_repo.save_registration, []

    def second_time(*args):
        calls.append(args)
        if len(calls) == 2:
            raise RuntimeError('panne')
        return usual(*args)
    agreed = school.check(LIST, cohort_id=school.first.id).json()['agreed']
    monkeypatch.setattr(runtime.student_record_repo, 'save_registration', second_time)
    with pytest.raises(RuntimeError, match='panne'):
        runtime.student_list_commands.enrol(school.owner, school.id, 'x.xlsx', excel(LIST), school.first.id, agreed)
    assert not school.students() and not runtime.campus_access.cohort_student_ids(school.first.id)


def test_what_was_checked_is_what_is_written():
    school = School()
    agreed = school.check(LIST, cohort_id=school.first.id).json()['agreed']
    answer = school.post('student-lists', LIST[:-1], cohort_id=school.first.id, agreed=agreed)
    assert (answer.status_code, answer.json()['detail']) == (409, 'student_list_changed')


def test_a_given_matricule_is_kept_and_a_new_one_never_collides():
    school = School()
    year = school.year.starts_on.year
    prefix = runtime.campus_repo.institution(school.id).slug[:8].strip('-').upper()
    rows = [('Nom', 'Prénom', 'Matricule'), ('A', 'B', f'{prefix}-{year}-000001'), ('C', 'D', '')]
    assert school.enrol(rows, cohort_id=school.first.id).json()['enrolled'] == 2
    assert {s.matricule for s in school.students()} == {f'{prefix}-{year}-000001', f'{prefix}-{year}-000002'}


def test_a_promotion_without_programme_is_refused():
    school = School()
    empty = school.cohort('BAC1 Médecine B')
    lines = school.check(LIST, cohort_id=empty.id).json()['lines']
    assert lines[0]['problems'] == ['promotion_without_programme']


def test_only_those_who_enrol_may_send_a_list():
    school, stranger = School(), account('Autre', f'{uuid4().hex}@example.test')
    for path in ('student-lists/check', 'student-lists'):
        assert school.post(path, LIST, actor=stranger, agreed='x').status_code == 403
    other = School()
    assert school.post('student-lists/check', LIST, actor=other.owner).status_code == 403
    assert school.check(LIST, cohort_id=other.first.id).json()['detail'] == 'student_list_promotion_not_found'


@pytest.mark.parametrize('name,content', [
    ('a.csv', 'Nom;Prénom\nKABEYA;Zoé\n'.encode()), ('a.csv', '\ufeffNom,Prénom\nKABEYA,Zoé\n'.encode()),
    ('a.csv', 'Nom;Prénom\r\nKABEYA;Zoé\r\n'.encode('cp1252')), ('A.TXT', 'Nom\tPrénom\nKABEYA\tZoé'.encode())])
def test_csv_from_any_excel(name, content):
    school = School()
    assert school.check(None, content=content, name=name, cohort_id=school.first.id).json()['lines'][0]['given_names'] == 'Zoé'


@pytest.mark.parametrize('content,refusal', [
    (b'PK\x03\x04 pas un classeur', 'spreadsheet_not_supported'), (b'%PDF-1.4', 'spreadsheet_not_supported'),
    (b'\xd0\xcf\x11\xe0ancien', 'spreadsheet_not_supported'), (b'', 'spreadsheet_empty'),
    (b'x' * (5 * 1024 * 1024 + 1), 'spreadsheet_too_big')])
def test_other_files_are_refused(content, refusal):
    assert School().check(None, content=content).json()['detail'] == refusal


def test_the_template_can_be_filled_and_sent():
    school = School()
    app.dependency_overrides[current_auth] = lambda: AuthContext(account_id=school.owner)
    book = load_workbook(BytesIO(client.get(f'{V1}/institutions/{school.id}/student-lists/template').content))
    sheet = book.worksheets[0]
    for cell, value in zip(sheet[2], ('KABEYA', 'Ilunga', 'Jean', '007', datetime(2004, 3, 25), '0970123456',
                                      'jean@example.test', 'BAC1 Médecine A'), strict=True):
        cell.value = value
    output = BytesIO()
    book.save(output)
    answer = school.check(None, content=output.getvalue())
    assert states(answer) == ['new'] and answer.json()['unused'] == []
    assert answer.json()['lines'][0]['matricule'] == '007'


def claim(path, **body):
    return client.post(f'/v1/identity/claims/{path}', json=body)


def enrolled_with_code():
    school = School()
    school.enrol(LIST, cohort_id=school.first.id)
    student = school.students()[0]
    path = f'{V1}/institutions/{school.id}/students/{student.id}/access-code'
    return school, student, lambda: client.post(path)


def test_the_student_takes_possession_of_the_account():
    school, student, ask = enrolled_with_code()
    assert runtime.accounts.get(student.account_id).email is None
    code, login = ask().json()['code'], f'{uuid4().hex}@example.test'
    assert claim('preview', code=code.lower()).json() == {'opened_by': 'Institut', 'display_name': 'Ilunga Jean KABEYA'}
    assert claim('accept', code=code, login=login, password='court').json()['detail'] == 'password_too_short'
    assert claim('accept', code=code, login='rien', password='Mot-de-passe-1').json()['detail'] == 'login_invalid'
    assert claim('accept', code=code, login=login, password='Mot-de-passe-1').json()['account_id'] == student.account_id
    signed_in = client.post('/v1/identity/login', json={'login': login, 'password': 'Mot-de-passe-1'})
    assert signed_in.json()['account_id'] == student.account_id
    assert runtime.student_record_queries.my_dossier(student.account_id, school.id)['awaits_owner'] is False
    again = claim('accept', code=code, login=f'x{login}', password='Mot-de-passe-1')
    assert (again.status_code, again.json()['detail']) == (409, 'account_claim_closed')
    assert ask().json()['detail'] == 'student_access_nobody_waiting'


def test_a_new_code_replaces_the_old_one_and_a_login_belongs_to_one_person():
    school, student, ask = enrolled_with_code()
    old, code = ask().json()['code'], ask().json()['code']
    assert claim('preview', code=old).status_code == 404
    taken = f'{uuid4().hex}@example.test'
    account('Déjà là', taken)
    assert claim('accept', code=code, login=taken, password='Mot-de-passe-1').json()['detail'] == 'login_already_exists'
    usual = runtime.account_claim_queries.now
    try:
        runtime.account_claim_queries.now = lambda: datetime.now(UTC) + timedelta(days=30)
        assert claim('preview', code=code).json()['detail'] == 'account_claim_expired'
    finally:
        runtime.account_claim_queries.now = usual


def test_nobody_signs_in_to_an_account_that_waits():
    _, student, _ = enrolled_with_code()
    with pytest.raises(ValueError):
        runtime.accounts.get(student.account_id).ensure_active()
    for login in (student.phone_number, '', '!'):
        assert client.post('/v1/identity/login', json={'login': login, 'password': '!'}).status_code in (401, 422)


def test_slips_for_a_promotion():
    school = School()
    school.enrol(LIST, cohort_id=school.first.id)
    url = f'{V1}/institutions/{school.id}/access-codes'
    answer = client.post(url, json={'cohort_id': school.first.id})
    assert answer.content.startswith(b'%PDF') and answer.headers['cache-control'] == 'no-store'
    import fitz
    text = fitz.open(stream=answer.content)[0].get_text()
    assert 'KABEYA' in text and 'Matricule' in text
    other = School()
    app.dependency_overrides[current_auth] = lambda: AuthContext(account_id=other.owner)
    assert client.post(url, json={'cohort_id': school.first.id}).status_code == 403
    student = school.students()[0]
    assert client.post(f'{V1}/institutions/{other.id}/students/{student.id}/access-code').status_code == 422
