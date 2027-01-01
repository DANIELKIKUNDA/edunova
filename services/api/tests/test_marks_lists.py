"""Marks enter from the spreadsheet a teacher keeps: compared first, then recorded all at once."""
from datetime import datetime
from io import BytesIO
from types import SimpleNamespace as N
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.main import app
from app.modules.gradebook.domain.marks_lists import EntryState, ListedStudent, read_marks
from app.modules.gradebook.domain.model import AttendanceOutcome, MarkState
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.runtime import runtime
from test_student_lists import School, account, excel

client = TestClient(app)
EXAM, TEST = N(id='e', title='Examen', max_score=20), N(id='t', title='Interrogation 1', max_score=10)
JEAN, ROSE = ListedStudent('j', 'M-1', 'Ilunga Jean KABEYA'), ListedStudent('r', 'M-2', 'Banza Rose MWAMBA')


@pytest.fixture(autouse=True)
def signed_out():
    yield
    app.dependency_overrides.pop(current_auth, None)


def read(rows, marks=(), students=(JEAN, ROSE), chosen=None, components=(EXAM, TEST)):
    return read_marks(rows, components, students, marks, chosen)


def mark(student, component, score, attendance='present', state='validated', note=None):
    return N(student_account_id=student, component_id=component, score=score, attendance=AttendanceOutcome(attendance),
             state=MarkState(state), row_version=3, note=note)


def test_a_list_as_teachers_keep_it():
    listed = read([('Anatomie 2026-2027',), (), ('N°', 'NOMS', 'Matricule', 'INTERROGATION 1 (/10)', 'Examen /20', 'Total'),
                   (1, 'KABEYA Ilunga Jean', 'm-1', '7,5', 14.0, 21.5), (2, 'MWAMBA Banza Rose', '', 'abs', None, ''),
                   ('', '', '', 7.5, 14, '')])
    assert [(x.number, x.student_id, x.component_id, x.written) for x in listed.entries] == [
        (4, 'j', 't', '7.5'), (4, 'j', 'e', '14'), (5, 'r', 't', 'ABS')]
    assert listed.unused == ('Total',) and listed.without_mark == ('Banza Rose MWAMBA',)


def test_what_the_gradebook_already_says():
    marks = [mark('j', 'e', 14.0), mark('r', 'e', 12.0, note='copie revue'), mark('j', 't', 5.0, state='draft')]
    same, draft, lowered = read([('Matricule', 'Examen', 'Interrogation 1'), ('M-1', 14, 5), ('M-2', 9, '')], marks).entries
    assert same.state == EntryState.SAME
    assert draft.state == EntryState.NEW and draft.before == '5'
    assert (lowered.state, lowered.before, lowered.lowered, lowered.note) == (EntryState.CHANGED, '12', True, 'copie revue')


def test_an_excuse_is_repeated_never_invented():
    marks = [mark('j', 'e', None, 'exempt', note='certificat')]
    repeated, invented = read([('Matricule', 'Examen'), ('M-1', 'EX'), ('M-2', 'AJ')], marks).entries
    assert repeated.state == EntryState.SAME and invented.problem == 'excuse_on_screen'


@pytest.mark.parametrize('cell,problem', [
    (21, 'mark_out_of_scale'), (-1, 'mark_out_of_scale'), ('14/10', 'mark_out_of_scale'), ('bien', 'mark_unreadable'),
    (datetime(2026, 5, 12), 'mark_unreadable'), (float('inf'), 'mark_unreadable'), (float('nan'), 'mark_unreadable'),
    ('14/20', None), (0, None), ('12,5', None)])
def test_a_mark_that_cannot_be_right(cell, problem):
    assert read([('Matricule', 'Examen'), ('M-1', cell)]).entries[0].problem == problem


def test_who_the_line_is_about():
    homonyms = (JEAN, ROSE, ListedStudent('k', 'M-3', 'Jean KABEYA Ilunga'))
    rows = [('Matricule', 'Nom complet', 'Examen'), ('M-9', 'KABEYA', 1), ('M-1', 'MWAMBA Rose', 1),
            ('', 'Kabeya Ilunga Jean', 1), ('', 'Inconnu', 1), ('M-2', 'MWAMBA', 1), ('', 'mwamba banza rose', 2)]
    assert [x.problem for x in read(rows, students=homonyms).entries] == [
        'student_unknown', 'student_name_differs', 'student_ambiguous', 'student_unknown', 'student_twice', 'student_twice']


@pytest.mark.parametrize('titles,refusal', [
    (('Matricule', 'Examen /10'), 'marks_list_scale_differs'), (('Matricule', 'Examen sur 10'), 'marks_list_scale_differs'),
    (('Matricule', 'Oral'), 'marks_list_marks_missing'), (('Matricule', 'Cote'), 'marks_list_marks_missing'),
    (('Examen', 'Interrogation 1'), 'marks_list_students_missing'), (('Matricule', 'Examen', 'EXAMEN /20'), 'marks_list_column_twice')])
def test_a_list_that_could_be_misread_is_refused(titles, refusal):
    with pytest.raises(ValueError, match=refusal):
        read([titles, ('M-1',) + (5,) * (len(titles) - 1)])


def test_a_chosen_evaluation_takes_the_only_column_of_marks():
    listed = read([('Matricule', 'Cote /10', 'Examen'), ('M-1', 8, 15)], chosen='t')
    assert [(x.component_id, x.written) for x in listed.entries] == [('t', '8')] and listed.unused == ('Examen',)


def test_two_evaluations_with_the_same_title_must_be_chosen():
    twins = (EXAM, N(id='e2', title='examen', max_score=20))
    rows = [('Matricule', 'Examen'), ('M-1', 8)]
    with pytest.raises(ValueError, match='marks_list_titles_repeat'):
        read(rows, components=twins)
    assert read(rows, components=twins, chosen='e2').entries[0].component_id == 'e2'


class Course:
    """A promotion of two students and an open gradebook, in the real application."""

    def __init__(self, opened=True):
        self.school = s = School()
        s.enrol([('Nom', 'Prénom', 'Matricule'), ('KABEYA', 'Jean', 'M-1'), ('MWAMBA', 'Rose', 'M-2')], cohort_id=s.first.id)
        self.jean, self.rose = sorted(s.students(), key=lambda x: x.matricule)
        line = runtime.academic_catalog_repo.courses(self.jean.curriculum_id)[0]
        t, me = runtime.teaching_commands, (s.owner, s.id)
        course = t.create_course(*me, code='C0', title='Cours')
        self.offering = t.create_offering(*me, course_id=course.id, cohort_id=s.first.id, academic_period_id=s.year.id, label='A')
        runtime.academic_delivery_commands.bind_offering(*me, self.offering.id, line.id)
        g = runtime.gradebook_commands
        self.book = g.create(*me, self.offering.id)
        self.test = g.add_component(*me, self.book.id, title='Interrogation', kind='test', weight_percent=40, max_score=10)
        self.exam = g.add_component(*me, self.book.id, title='Examen', kind='exam', weight_percent=60, max_score=20)
        if opened:
            g.open(*me, self.book.id, runtime.gradebook_repo.gradebook(s.id, self.book.id).row_version)
        self.url = f'/v1/gradebook/institutions/{s.id}/gradebooks/{self.book.id}/marks-lists'

    def post(self, rows, path='', actor=None, content=None, **fields):
        app.dependency_overrides[current_auth] = lambda: AuthContext(account_id=actor or self.school.owner)
        return client.post(self.url + path, data=fields, files={'file': ('cotes.xlsx', content or excel(rows))})

    def check(self, rows, **more):
        return self.post(rows, '/check', **more)

    def record(self, rows, **more):
        return self.post(rows, agreed=self.check(rows).json()['agreed'], **more)

    def marks(self):
        return {(m.student_account_id, m.component_id): m for m in runtime.gradebook_repo.marks(self.book.id)}


LIST = [('Matricule', 'Nom', 'Interrogation', 'Examen'), ('M-1', 'KABEYA', 7, 14), ('M-2', 'MWAMBA', 6.5, 'ABS')]


def test_checking_writes_nothing_then_every_mark_is_recorded_once():
    c = Course()
    assert [x['state'] for x in c.check(LIST).json()['entries']] == ['new'] * 4 and not c.marks()
    assert c.record(LIST).json() == {'recorded': 4}
    mark_ = c.marks()[c.rose.account_id, c.exam.id]
    assert mark_.attendance == AttendanceOutcome.ABSENT and mark_.state == MarkState.VALIDATED
    assert mark_.source_ref.startswith('list:')
    assert [x['state'] for x in c.check(LIST).json()['entries']] == ['same'] * 4
    assert c.record(LIST).json()['detail'] == 'marks_list_nothing_new'


def test_a_wrong_mark_stops_everything_unless_it_is_left_out():
    c, rows = Course(), [*LIST[:2], ('M-2', 'MWAMBA', 11, 12)]
    assert c.record(rows).json()['detail'] == 'marks_list_to_correct' and not c.marks()
    assert c.record(rows, leave_out_wrong=True).json() == {'recorded': 3}


def test_an_empty_cell_erases_nothing_and_a_correction_keeps_its_history():
    c = Course()
    c.record(LIST)
    rows = [LIST[0], ('M-1', 'KABEYA', '', 16)]
    entry = c.check(rows).json()['entries'][0]
    assert (entry['before'], entry['mark'], entry['lowered']) == ('14', '16', False)
    assert c.record(rows).json() == {'recorded': 1}
    assert c.marks()[c.jean.account_id, c.test.id].score == 7
    assert c.marks()[c.jean.account_id, c.exam.id].row_version == 2


def test_a_mark_entered_meanwhile_is_not_overwritten_blindly():
    c = Course()
    agreed = c.check(LIST).json()['agreed']
    runtime.gradebook_commands.set_mark(c.school.owner, c.school.id, c.book.id, c.exam.id, c.jean.account_id, score=3)
    answer = c.post(LIST, agreed=agreed)
    assert (answer.status_code, answer.json()['detail']) == (409, 'marks_list_changed')
    assert len(c.marks()) == 1


def test_a_failure_halfway_leaves_no_mark(monkeypatch):
    c, usual, calls = Course(), runtime.gradebook_repo.save_mark, []
    agreed = c.check(LIST).json()['agreed']

    def third_time(*args):
        calls.append(args)
        if len(calls) == 3:
            raise RuntimeError('panne')
        return usual(*args)
    monkeypatch.setattr(runtime.gradebook_repo, 'save_mark', third_time)
    with pytest.raises(RuntimeError, match='panne'):
        runtime.marks_list_commands.record(c.school.owner, c.school.id, c.book.id, 'x.xlsx', excel(LIST), None, agreed)
    assert not c.marks()


def test_a_closed_gradebook_takes_no_list():
    c = Course(opened=False)
    assert c.check(LIST).json()['detail'] == 'gradebook_not_open'
    c = Course()
    c.record(LIST)
    runtime.gradebook_commands.lock(c.school.owner, c.school.id, c.book.id,
                                    runtime.gradebook_repo.gradebook(c.school.id, c.book.id).row_version)
    assert c.check(LIST).json()['detail'] == 'gradebook_locked'


def test_only_those_who_enter_marks():
    c, stranger, other = Course(), account('Autre', f'{uuid4().hex}@example.test'), School()
    for actor in (stranger, other.owner, c.jean.account_id):
        assert c.check(LIST, actor=actor).status_code == 403
        assert c.post(LIST, actor=actor, agreed='x').status_code == 403
        assert client.get(c.url + '/sheet').status_code == 403
    elsewhere = c.url.replace(c.school.id, other.id)
    app.dependency_overrides[current_auth] = lambda: AuthContext(account_id=other.owner)
    assert client.get(elsewhere + '/sheet').json()['detail'] == 'gradebook_not_found'


def test_the_sheet_is_filled_and_sent_back():
    c = Course()
    c.record([LIST[0], LIST[1]])
    book = load_workbook(BytesIO(client.get(c.url + '/sheet').content))
    sheet = book.worksheets[0]
    assert [x.value for x in sheet[1]] == ['Matricule', 'Nom complet', 'Interrogation /10', 'Examen /20']
    assert [x.value for x in sheet[2]] == ['M-1', 'Jean KABEYA', 7, 14]
    sheet['C3'], sheet['D3'] = 9, 'ABS'
    output = BytesIO()
    book.save(output)
    answer = c.check(None, content=output.getvalue()).json()
    assert [x['state'] for x in answer['entries']] == ['same', 'same', 'new', 'new']
    assert answer['unused'] == [] and answer['without_mark'] == []


def test_a_student_the_course_does_not_expect():
    c = Course()
    from marks import exempt
    exempt(c.rose.id)
    entries = c.check(LIST).json()['entries']
    assert [x['problem'] for x in entries] == [None, None, 'student_not_eligible', 'student_not_eligible']
