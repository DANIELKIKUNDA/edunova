"""Each institution names its functions, ticks what they allow, and decides what a debt blocks."""
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.access_control.domain.catalog import ALL, CATALOG, DEFAULTS, DEFAULT_TITLES, LIMITABLE, Permission as P, complete
from app.modules.access_control.domain.model import Grant, Profile, Rights, role_grants
from app.modules.campus.domain.model import CampusRole, UnitKind
from app.runtime import runtime
from test_student_finance_phase6 import finance_student
from test_student_records_cqrs import _ready_to_matriculate

client = TestClient(app)
access, holds = runtime.access_commands, runtime.student_hold_commands


def member(owner, institution, role, unit=None):
    account = 'acc-' + uuid4().hex
    runtime.campus_commands.invite_member(owner, institution, account_id=account, role=role, unit_id=unit)
    runtime.campus_commands.accept_invitation(account, institution)
    return account


def tune(actor, institution, role, **changes):
    now = runtime.access_queries.profile(institution, role)
    return access.change_profile(actor, institution, role, changes.get('title', now.title),
                                 changes.get('permissions', now.permissions), now.row_version)


def test_every_permission_is_described_once_and_every_role_has_a_starting_point():
    assert [i.code for i in CATALOG].count(P.STUDENT_OPEN) == 1 and {i.code for i in CATALOG} == ALL
    assert set(DEFAULTS) == set(DEFAULT_TITLES) == {r.value for r in CampusRole}
    assert all(complete(granted) == granted for granted in DEFAULTS.values())


def test_a_box_brings_what_it_needs():
    assert complete({P.FINANCE_REFUND}) == {P.FINANCE_REFUND, P.FINANCE_STUDENT_VIEW, P.FINANCE_VIEW}


def test_a_role_attached_to_a_unit_stays_inside_it():
    rights = Rights(role_grants('faculty_admin', DEFAULTS['faculty_admin'], frozenset({'medicine'})))
    assert rights.allows_for(P.STUDENT_ACADEMICS, 'medicine') and not rights.allows_for(P.STUDENT_ACADEMICS, 'law')
    assert not rights.allows(P.STUDENT_ACADEMICS) and rights.allows(P.REQUESTS_VIEW)
    assert rights.units_for(P.STUDENT_OPEN) == {'medicine'} and rights.units_for(P.FINANCE_VIEW) == frozenset()


def test_functions_add_up():
    rights = Rights((Grant(frozenset({P.STUDENT_OPEN}), frozenset({'day'})), Grant(frozenset({P.STUDENT_OPEN}), frozenset({'evening'}))))
    assert rights.units_for(P.STUDENT_OPEN) == {'day', 'evening'}


def test_the_owner_and_the_student_cannot_be_reshaped():
    for role in ('owner', 'student'):
        with pytest.raises(ValueError, match='access_profile_fixed'):
            Profile.starting('i', role).change('Autre', [], 0, 'a', datetime.now(UTC))


def test_ticking_and_unticking_changes_what_the_server_allows_at_once():
    owner, inst, _, student, *_ = finance_student('ac' + uuid4().hex[:6])
    registrar = member(owner, inst.id, CampusRole.REGISTRAR)
    read = lambda: runtime.student_overview_queries.overview(registrar, inst.id, student.id)
    assert 'balances' not in read()['finance']

    tune(owner, inst.id, 'registrar', title='Appariteur central',
         permissions=DEFAULTS['registrar'] | {P.STUDENT_FINANCE})
    assert read()['finance']['balances']
    assert runtime.access_queries.mine(registrar, inst.id)['titles'] == ['Appariteur central']

    tune(owner, inst.id, 'registrar', permissions={P.STUDENT_OPEN})
    assert read()['sections'] == ['identity']
    with pytest.raises(PermissionError):
        runtime.student_record_queries.list(registrar, inst.id)
    with pytest.raises(PermissionError):
        runtime.service_desk_queries.queue(registrar, inst.id)

    other_owner, other, *_ = finance_student('ad' + uuid4().hex[:6])
    assert runtime.access_queries.profile(other.id, 'registrar').title == 'Apparitorat'
    with pytest.raises(PermissionError):
        runtime.access_queries.settings(owner, other.id)


def test_a_created_function_is_given_for_one_unit_only():
    owner, inst, _, student, *_ = finance_student('ae' + uuid4().hex[:6])
    teacher = member(owner, inst.id, CampusRole.TEACHER)
    elsewhere = runtime.campus_commands.add_unit(owner, inst.id, kind=UnitKind.FACULTY, name='Droit', code='DR' + uuid4().hex[:4])
    head = access.create_profile(owner, inst.id, 'Chef de section soir', ['student.academics'])
    assert head['permissions'] == ['student.academics', 'student.open']

    far = access.assign(owner, inst.id, teacher, head['key'], elsewhere.id)
    assert runtime.student_overview_queries.search(teacher, inst.id, student.matricule)['students'] == []
    with pytest.raises(PermissionError):
        runtime.student_overview_queries.overview(teacher, inst.id, student.id)

    access.assign(owner, inst.id, teacher, head['key'], student.program_unit_id)
    seen = runtime.student_overview_queries.overview(teacher, inst.id, student.id)
    assert seen['sections'] == ['academics', 'identity']
    assert len(runtime.student_overview_queries.search(teacher, inst.id, student.matricule)['students']) == 1
    with pytest.raises(ValueError, match='already_given'):
        access.assign(owner, inst.id, teacher, head['key'], elsewhere.id)
    access.unassign(owner, inst.id, far['id'])

    cash = access.create_profile(owner, inst.id, 'Caisse du soir', ['finance.cash_open'])
    with pytest.raises(ValueError, match='not_limitable'):
        access.assign(owner, inst.id, teacher, cash['key'], elsewhere.id)
    access.assign(owner, inst.id, teacher, cash['key'])
    assert runtime.student_finance_queries.board(teacher, inst.id)
    student_account = student.account_id
    with pytest.raises(ValueError, match='active_staff_required'):
        access.assign(owner, inst.id, student_account, cash['key'])


def test_nobody_gives_or_removes_a_power_they_do_not_hold():
    owner, inst, *_ = finance_student('af' + uuid4().hex[:6])
    auditor = member(owner, inst.id, CampusRole.AUDITOR)
    with pytest.raises(PermissionError):
        tune(auditor, inst.id, 'auditor', permissions=ALL)
    tune(owner, inst.id, 'auditor', permissions=DEFAULTS['auditor'] | {P.SETTINGS_ACCESS, P.SETTINGS_ASSIGN})
    for role, wanted in (('auditor', ALL), ('rector', {P.STUDENT_OPEN})):
        with pytest.raises(PermissionError, match='access_beyond_own_rights'):
            tune(auditor, inst.id, role, permissions=wanted)
    boss = access.create_profile(owner, inst.id, 'Tout', ALL)
    with pytest.raises(PermissionError, match='access_beyond_own_rights'):
        access.assign(auditor, inst.id, auditor, boss['key'])


def test_two_people_cannot_overwrite_each_other():
    owner, inst, *_ = finance_student('ag' + uuid4().hex[:6])
    access.change_profile(owner, inst.id, 'teacher', 'Professeur', [], 0)
    with pytest.raises(ValueError, match='concurrent'):
        access.change_profile(owner, inst.id, 'teacher', 'Assistant', [], 0)


def test_an_institute_renames_its_functions_without_changing_their_powers():
    owner, inst, *_ = finance_student('ah' + uuid4().hex[:6])
    tune(owner, inst.id, 'registrar', permissions={P.STUDENT_OPEN})
    access.apply_model(owner, inst.id, 'institute')
    titles = {p['key']: p for p in runtime.access_queries.settings(owner, inst.id)['profiles']}
    assert titles['rector']['title'] == 'Directeur général' and titles['faculty_admin']['title'] == 'Chef de section'
    assert titles['registrar']['permissions'] == ['student.open']


def test_the_registrar_really_enrols_and_loses_it_when_unticked():
    owner, inst, applicant, review, cohort = _ready_to_matriculate('reg' + uuid4().hex[:6])
    registrar = member(owner, inst.id, CampusRole.REGISTRAR)
    tune(owner, inst.id, 'registrar', permissions=DEFAULTS['registrar'] - {P.RECORDS_MATRICULATE})
    with pytest.raises(PermissionError):
        runtime.student_record_commands.matriculate(registrar, inst.id, review.id, cohort.id)
    tune(owner, inst.id, 'registrar', permissions=DEFAULTS['registrar'])
    student = runtime.student_record_commands.matriculate(registrar, inst.id, review.id, cohort.id)
    assert student.account_id == applicant.account_id


def test_a_debt_blocks_only_what_the_institution_chose(monkeypatch):
    owner, inst, _, student, *_ = finance_student('ai' + uuid4().hex[:6])
    late = datetime(2027, 9, 30, tzinfo=UTC)  # after the first due date
    monkeypatch.setattr(runtime.student_hold_queries, 'now', lambda: late)
    monkeypatch.setattr(runtime.student_overview_queries, 'now', lambda: late)
    overdue = lambda: next(p for p in runtime.student_overview_queries.overview(owner, inst.id, student.id)['attention']
                           if p['code'] == 'payment_overdue')
    assert overdue()['blocking'] is False
    runtime.student_hold_queries.ensure_clear(inst.id, student.id, 'transcript')

    clear = lambda process: runtime.student_hold_queries.ensure_clear(inst.id, student.id, process)
    holds.change_policy(owner, inst.id, {'payment_overdue': ['transcript', 'marks']}, 0)
    assert overdue()['blocks'] == ('marks', 'transcript')
    with pytest.raises(ValueError, match='student_hold_payment_overdue'):
        clear('transcript')
    clear('registration')
    own = runtime.student_overview_queries.my_overview(student.account_id, inst.id)
    assert own['academics']['marks_hidden'] is True
    seen = runtime.student_overview_queries.overview(owner, inst.id, student.id)
    assert seen['academics']['marks_hidden'] is False

    officer = member(owner, inst.id, CampusRole.FINANCE_OFFICER)
    registrar = member(owner, inst.id, CampusRole.REGISTRAR)
    until = datetime(2027, 10, 15).date()
    with pytest.raises(PermissionError):
        holds.waive(registrar, inst.id, student.id, ['transcript'], 'Accord verbal', until)
    with pytest.raises(PermissionError):
        holds.change_policy(registrar, inst.id, {}, 1)
    holds.waive(officer, inst.id, student.id, ['transcript'], 'Échéancier accepté', until)
    clear('transcript')
    assert overdue()['blocks'] == ('marks',)
    monkeypatch.setattr(runtime.student_hold_queries, 'now', lambda: datetime(2027, 10, 16, tzinfo=UTC))
    with pytest.raises(ValueError, match='student_hold_payment_overdue'):
        clear('transcript')


def test_a_hold_placed_by_hand_stops_then_is_released_and_stays_in_history():
    owner, inst, _, student, *_ = finance_student('ak' + uuid4().hex[:6])
    registrar = member(owner, inst.id, CampusRole.REGISTRAR)
    clear = lambda process: runtime.student_hold_queries.ensure_clear(inst.id, student.id, process)
    with pytest.raises(ValueError, match='student_hold_process_required'):
        holds.place(registrar, inst.id, student.id, 'Diplôme d’État manquant', [])
    hold = holds.place(registrar, inst.id, student.id, 'Diplôme d’État manquant', ['diploma', 'library'])
    for process in ('diploma', 'library'):
        with pytest.raises(ValueError, match='student_hold_placed'):
            clear(process)
    with pytest.raises(ValueError, match='student_hold_placed'):
        runtime.student_hold_queries.ensure_account_clear(inst.id, student.account_id, 'library')
    point = next(p for p in runtime.student_overview_queries.my_overview(student.account_id, inst.id)['attention']
                 if p['code'] == 'placed')
    assert point['label'] == 'Diplôme d’État manquant'

    cashier = member(owner, inst.id, CampusRole.CASHIER)
    with pytest.raises(PermissionError):
        holds.release(cashier, inst.id, student.id, hold['id'], 'Pièce reçue')
    holds.release(registrar, inst.id, student.id, hold['id'], 'Pièce reçue')
    clear('diploma')
    with pytest.raises(ValueError, match='not_active'):
        holds.release(registrar, inst.id, student.id, hold['id'], 'Encore')
    history = runtime.student_hold_queries.of_student(registrar, inst.id, student.id)['placed']
    assert [(h['active'], h['release_note']) for h in history] == [(False, 'Pièce reçue')]
    other_owner, other, *_ = finance_student('al' + uuid4().hex[:6])
    with pytest.raises(ValueError, match='not_found'):
        holds.place(other_owner, other.id, student.id, 'Autre établissement', ['diploma'])


def test_documents_ask_before_they_are_issued():
    from app.modules.official_documents.domain.policies import held_process
    from app.modules.service_desk.domain.model import RequestKind
    from app.modules.student_holds.domain.model import Process
    assert {held_process(k.value) for k in RequestKind} == {None, Process.ATTESTATION, Process.TRANSCRIPT, Process.DIPLOMA}


def test_an_evening_section_has_its_own_head_and_faculties():
    owner, inst, *_ = finance_student('aj' + uuid4().hex[:6])
    add = lambda kind, name, parent=None: runtime.campus_commands.add_unit(
        owner, inst.id, kind=kind, name=name, code=uuid4().hex[:8], parent_id=parent)
    evening = add(UnitKind.SECTION, 'Section du soir')
    law = add(UnitKind.FACULTY, 'Droit du soir', evening.id)
    programme = add(UnitKind.PROGRAM, 'Droit public', law.id)
    head = access.create_profile(owner, inst.id, 'Chef de section soir', ['records.matriculate'])
    teacher = member(owner, inst.id, CampusRole.TEACHER)
    access.assign(owner, inst.id, teacher, head['key'], evening.id)
    rights = runtime.access_queries.rights_of(inst.id, teacher)
    assert rights.allows_for(P.RECORDS_MATRICULATE, programme.id) and not rights.allows(P.RECORDS_MATRICULATE)
    names = {m['account_id']: m['name'] for m in runtime.access_queries.settings(owner, inst.id)['members']}
    assert teacher in names


def test_the_settings_are_closed_without_a_session():
    for method, path in (('get', 'access/institutions/i/settings'), ('get', 'student-holds/institutions/i/rules')):
        assert getattr(client, method)('/v1/' + path).status_code == 401


def _sources():
    from pathlib import Path
    modules = Path(__file__).resolve().parents[1] / 'app' / 'modules'
    for path in modules.rglob('*.py'):
        if path.name != 'catalog.py' and '/application/' in path.as_posix() or path.parent.name == 'api':
            yield path, path.read_text()


def test_every_box_is_obeyed_by_the_server():
    """A box nobody checks would promise a protection that does not exist."""
    import re
    code = '\n'.join(text for _, text in _sources())
    asked = set(re.findall(r'\b(?:P|Permission)\.([A-Z_]+)\b', code))
    # The sections of a student's file are matched by name, one per permission.
    from app.modules.student_overview.domain.access import Section
    asked |= {f'STUDENT_{s.name}' for s in Section}
    assert {p.name for p in P} - asked == set()


def test_no_context_decides_from_a_list_of_roles():
    import re
    from pathlib import Path
    modules = Path(__file__).resolve().parents[1] / 'app' / 'modules'
    institution = {p.name for p in modules.iterdir()} - {
        'access_control', 'platform_governance', 'editorial', 'publication', 'knowledge_graph', 'content_factory', 'ingestion'}
    listed = [f'{path.parent.parent.name}/{path.name}' for name in institution for path in (modules / name).rglob('*.py')
              if re.search(r"_ROLES\s*=\s*(frozenset|\{)|\{\s*'owner',\s*'rector'", path.read_text())]
    assert listed == []


def test_a_teacher_acts_in_their_own_courses_only():
    rights = Rights(role_grants('teacher', DEFAULTS['teacher'], None))
    assert rights.allows_in_own_courses(P.MARKS_PUBLISH)
    assert not rights.allows(P.MARKS_PUBLISH) and not rights.allows_for(P.MARKS_PUBLISH, "any")
