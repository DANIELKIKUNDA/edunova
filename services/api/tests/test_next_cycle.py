"""From one degree to the next programme: the same file, the same number, and credits that do not mix."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as N

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.graduation.domain.completion import of_present_cycle
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.modules.jury.domain.policies import begins_programme
from app.modules.official_documents.domain.policies import transcript_courses, transcript_lines
from app.modules.student_overview.domain.model import of_present_cycle as shown_cycle
from app.modules.student_records.application.contracts import CourseStatus
from app.modules.student_records.domain.cycles import ensure_may_return
from app.runtime import runtime as r
from test_graduation import Ending
from test_student_lists import Enrolled, read
from test_year_moves import after

client = TestClient(app)


@pytest.fixture(autouse=True)
def signed_out():
    yield
    app.dependency_overrides.pop(current_auth, None)


class Graduated:
    """A and C hold a degree, B has to take the year again; a master's begins next year."""
    def __init__(self):
        self.end = e = Ending()
        self.master, _ = after(e.y)
        self.awards = e.confer()
        self.me, self.iid = e.me, e.me[1]
        self.one, self.other, self.third = (s.id for s in e.y.students)

    def enter(self, *ids):
        return r.next_cycle_commands.enter(*self.me, self.master.id, list(ids))

    def file(self, id):
        return r.student_record_repo.get(id)


def test_only_someone_who_left_may_come_back():
    for state in ('graduated', 'withdrawn', 'archived'):
        ensure_may_return(N(state=state))
    for state in ('active', 'suspended'):
        with pytest.raises(ValueError, match='already_exists'):
            ensure_may_return(N(state=state))


def test_a_cycle_counts_alone():
    regs = [N(id=1, cycle=1), N(id=2, cycle=2)]
    assert [x.id for x in of_present_cycle(N(cycle=2), regs)] == [2] == [x.id for x in shown_cycle(regs)]
    assert shown_cycle([]) == ()
    plan = [N(semester=1, level='M1'), N(semester=3, level='M2')]
    assert begins_programme(plan, 'm 1') and not begins_programme(plan, 'M2') and not begins_programme([], 'M1')


def test_a_transcript_says_which_cycle_once_there_are_several():
    course = lambda id, reg: N(id=id, registration_id=reg, state=CourseStatus.VALIDATED, semester=1, course_code=id, course_title=id,
                               credits=5, curriculum_course_id=id)
    regs = [N(id='r2', state='completed', cycle=2), N(id='r1', state='completed', cycle=1)]
    courses = [course('M', 'r2'), course('L', 'r1')]
    ordered = transcript_courses(regs, courses)
    assert [c.id for c in ordered] == ['L', 'M']
    results = [N(course_registration_id=c.id, passed=True, percent=60, gradebook_id='g', offering_id='o', evidence_hash='h',
                 published_at=datetime(2027, 1, 1, tzinfo=UTC)) for c in courses]
    lines, _ = transcript_lines(ordered, results, {x.id: x.cycle for x in regs})
    assert [x.split(' | ')[0] for x in lines] == ['Cycle 1', 'Cycle 2']
    assert transcript_lines(ordered[:1], results, {'r1': 1})[0][0].startswith('S1')


def test_a_list_never_opens_a_second_file_for_a_former_student():
    rows = [('Nom', 'Prénom', 'Matricule', 'Date de naissance'), ('KABEYA', 'Jean', 'M1', ''), ('MBAYO', 'Luc', '', '01/02/2003'),
            ('MBAYO', 'Luc', 'X9', '01/02/2004')]
    gone = [Enrolled('KABEYA', 'Jean', 'M1', state='graduated'),
            Enrolled('MBAYO', 'Luc', 'M2', '2003-02-01', 'ailleurs', 'withdrawn')]
    assert [x.problems for x in read(rows, gone)] == [('former_student',), ('former_student',), ()]


def test_graduates_enter_a_masters_in_the_same_file():
    g = Graduated()
    assert {p.name for p, *_ in r.next_cycle_queries.entrances(*g.me)} >= {g.master.name}
    assert {s.id for s, _ in r.next_cycle_queries.graduates(*g.me)} == {g.one, g.third}
    before = g.file(g.one)
    r.student_hold_commands.place(*g.me, g.third, 'Livre à rendre', ['registration'])
    entered, held = g.enter(g.one, g.third)
    assert ([s.id for s in entered], [s.id for s in held]) == ([g.one], [g.third])
    now = g.file(g.one)
    assert (now.matricule, now.account_id, now.state, now.cycle, now.cohort_id) == (
        before.matricule, before.account_id, 'active', 2, g.master.id)
    assert g.file(g.third).state == 'graduated'
    old, new = r.student_record_repo.registrations(g.one)
    assert [(x.state, x.cycle) for x in (old, new)] == [('completed', 1), ('enrolled', 2)]
    assert r.student_record_repo.events(g.one)[-1].event_type == 'cycle_started'
    assert g.iid and r.campus_access.enrolled_cohort_ids(g.iid, now.account_id) >= {g.master.id}
    assert {s.id for s, _ in r.next_cycle_queries.graduates(*g.me)} == {g.third}
    progress = r.student_overview_queries.my_overview(now.account_id, g.iid)['academics']['progress']
    assert progress['earned'] == 0
    assert len(r.graduation_queries.mine(now.account_id, g.iid)) == 1  # the first degree stays in view
    for again in (g.one, g.other, 'inconnu'):
        with pytest.raises(ValueError, match='graduate_required'):
            g.enter(again)


def test_the_credits_of_the_first_degree_do_not_make_the_second():
    g = Graduated()
    g.enter(g.one)
    lines, _ = r.graduation_queries.check(*g.me, **g.end.ask(cohort_id=g.master.id, title='Master en Médecine'))
    line, = lines
    assert (line.student_id, line.credits, line.problem, line.cycle) == (g.one, 0, 'decision_missing', 2)


def test_withdrawing_the_first_degree_leaves_the_present_studies_open():
    g = Graduated()
    g.enter(g.one)
    first = next(a for a in g.awards if a.student_id == g.one)
    r.graduation_commands.withdraw(*g.me, first.id, 'Relevé falsifié')
    now = g.file(g.one)
    assert (now.state, now.cycle) == ('active', 2)
    assert r.student_record_repo.events(g.one)[-1].event_type == 'degree_withdrawn'


def test_everybody_or_nobody(monkeypatch):
    g = Graduated()
    usual, calls = r.student_record_repo.save_course_registrations, []

    def second_time(rows):
        calls.append(rows)
        if len(calls) == 2:
            raise RuntimeError('panne')
        return usual(rows)
    with monkeypatch.context() as broken:
        broken.setattr(r.student_record_repo, 'save_course_registrations', second_time)
        with pytest.raises(RuntimeError, match='panne'):
            g.enter(g.one, g.third)
    assert {g.file(x).state.value for x in (g.one, g.third)} == {'graduated'}


def test_a_place_outside_the_entrances_is_refused():
    g = Graduated()
    with pytest.raises(ValueError, match='entrance_not_found'):
        r.next_cycle_commands.enter(*g.me, 'ailleurs', [g.one])
    with pytest.raises(ValueError, match='year_already_registered'):
        r.next_cycle_commands.enter(*g.me, g.end.cohort, [g.one])


def admitted(g, account_id):
    """The same person applies to the master's with the account they already have."""
    plan = r.academic_catalog_access.cohort_curriculum_id(g.iid, g.master.id)
    now, calls = datetime.now(UTC), r.admission_campaign_commands
    campaign = calls.create(*g.me, program_unit_id=g.master.program_unit_id, academic_year_id=g.master.academic_period_id,
                            curriculum_id=plan, slug='master', title='Admission en Master', summary='',
                            opens_at=now - timedelta(days=1), closes_at=now + timedelta(days=1))
    calls.add_requirement(*g.me, campaign.id, code='LICENCE', label='Licence', required=True, document_required=True)
    calls.publish(*g.me, campaign.id, 1)
    desk, center = r.applications_commands, r.admission_center_commands
    file = desk.create(account_id, campaign.id, given_names='Aline', family_name='Mukendi')
    paper = desk.upload(account_id, file.id, 'LICENCE', 'licence.pdf', 'application/pdf', b'%PDF-1.4\nfictif')
    desk.accept_consent(account_id, file.id, 'privacy', '2026-10', 'privacy')
    desk.accept_consent(account_id, file.id, 'application_declaration', '2026-10', 'declaration')
    desk.submit(account_id, file.id, file.row_version)
    review = center.intake(*g.me, file.id)
    center.review_document(*g.me, review.id, paper.id, 'accepted')
    review = center.mark_complete(*g.me, review.id, review.row_version)
    return center.decide(*g.me, review.id, review.row_version, 'admitted')


def test_an_admission_reopens_the_file_instead_of_opening_another():
    g = Graduated()
    before = g.file(g.one)
    review = admitted(g, before.account_id)
    enter = lambda: r.student_record_commands.matriculate(*g.me, review.id, g.master.id)
    hold = r.student_hold_commands.place(*g.me, g.one, 'Frais impayés', ['registration'])
    with pytest.raises((PermissionError, ValueError), match='student_hold'):
        enter()
    r.student_hold_commands.release(*g.me, g.one, hold['id'], 'Payé')
    now = enter()
    assert (now.id, now.matricule, now.cycle, now.state, now.family_name) == (
        before.id, before.matricule, 2, 'active', before.family_name)
    assert enter().cycle == 2  # sent twice, done once
    assert len(r.student_record_repo.list_by_institution(g.iid)) == 3


def test_a_student_still_here_is_not_matriculated_again():
    g = Graduated()
    review = admitted(g, g.file(g.other).account_id)
    with pytest.raises(ValueError, match='record_already_exists'):
        r.student_record_commands.matriculate(*g.me, review.id, g.master.id)


def test_over_http():
    g = Graduated()
    path = f'/v1/student-records/institutions/{g.iid}/next-cycle'
    sign = lambda who: app.dependency_overrides.update({current_auth: lambda: AuthContext(account_id=who)})
    sign(g.file(g.one).account_id)
    assert client.get(path).status_code == 403
    sign(g.me[0])
    seen = client.get(path).json()
    assert {x['id'] for x in seen['graduates']} == {g.one, g.third}
    assert seen['graduates'][0]['title'] == 'Graduat en Médecine'
    body = {'cohort_id': g.master.id, 'student_ids': [g.one, g.third]}
    assert client.post(path, json=body).json() == {'entered': 2, 'held': []}
    assert client.post(path, json=body).status_code == 422
    dossier = client.get(f'/v1/student-records/institutions/{g.iid}/students/{g.one}').json()
    assert [x['cycle'] for x in dossier['registrations']] == [1, 2]
