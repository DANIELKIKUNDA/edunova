"""A missing mark is neither a zero nor a pass: the file waits, and the jury says why."""
from types import SimpleNamespace as Obj
from uuid import uuid4

import pytest

from marks import exempt
from app.modules.jury.domain.policies import next_step, prior_sessions, reason_to_postpone, students_who_passed
from app.runtime import runtime
from test_candidate_applications_phase3 import consent
from test_student_records_phase5 import admitted_student


def files(**decisions):
    return [Obj(student_id=s, decision=d) for s, d in decisions.items()]


def test_a_jury_postpones_incomplete_files_only_for_a_stated_reason():
    complete = files(a='pass', b='retake')
    assert reason_to_postpone(complete, ['a', 'b'], 'inutile') is None
    for outcomes, expected in ((files(a='pass', b='deferred'), ['a', 'b']), (files(a='pass'), ['a', 'forgotten'])):
        for empty in (None, '  '):
            with pytest.raises(ValueError, match='jury_files_awaiting_marks'):
                reason_to_postpone(outcomes, expected, empty)
        assert reason_to_postpone(outcomes, expected, ' Copies perdues ') == 'Copies perdues'
    with pytest.raises(ValueError, match='jury_no_complete_file'):
        reason_to_postpone(files(a='deferred'), ['a'], 'Motif')


def test_a_session_waits_for_marks_before_votes():
    step = lambda files, waiting, to_vote: next_step('draft', 1, 1, True, files, to_vote, False, waiting)
    assert step(3, 3, 0) == 'marks' and step(3, 1, 2) == 'vote' and step(3, 1, 0) == 'lock'


def test_only_the_same_year_and_semesters_count_as_an_earlier_session():
    make = lambda id, open=False, semesters=(1,), year='y': Obj(
        id=id, is_open=open, cohort_id='c', academic_year_id=year, curriculum_id='k', rules=Obj(semesters=semesters))
    others = [make('now'), make('first'), make('draft', open=True), make('second-term', semesters=(2,)), make('last-year', year='x')]
    assert [s.id for s in prior_sessions(others[0], others)] == ['first']
    assert students_who_passed(files(a='pass', b='retake', c='deferred')) == {'a'}


def classmates():
    admin, inst, app, _, cohort, first = admitted_student('wait' + uuid4().hex[:6])
    other, desk, center = uuid4().hex, runtime.applications_commands, runtime.admission_center_commands
    file = desk.create(other, app.campaign_id, given_names='Second', family_name='Fictif')
    paper = desk.upload(other, file.id, 'DIPLOME', 'd.pdf', 'application/pdf', b'%PDF-1.4\nfictif')
    consent(other, file.id)
    file = desk.submit(other, file.id, file.row_version)
    review = center.intake(admin, inst.id, file.id)
    center.review_document(admin, inst.id, review.id, paper.id, 'accepted')
    review = center.mark_complete(admin, inst.id, review.id, review.row_version)
    review = center.decide(admin, inst.id, review.id, review.row_version, 'admitted')
    return admin, inst, cohort, first, runtime.student_record_commands.matriculate(admin, inst.id, review.id, cohort.id)


def test_from_a_missing_mark_to_the_later_session():
    admin, inst, cohort, complete, waiting = classmates()
    exempt(complete.id)
    jury, queries = runtime.jury_commands, runtime.jury_queries
    new = lambda name: jury.create(admin, inst.id, cohort.id, cohort.academic_period_id, complete.curriculum_id, name, 0, rules={'pass_mark': 10})
    first = new('Première')
    jury.add_member(admin, inst.id, first.id, admin, 'president')
    jury.evaluate_all(admin, inst.id, first.id, 'Cotes officielles')
    board = queries.board(admin, inst.id, first.id)
    missing = {s['student_id']: s['missing'] for s in board['students']}
    assert board['waiting'] == 1 and missing[complete.id] == [] and missing[waiting.id]
    with pytest.raises(ValueError, match='jury_marks_missing'):
        jury.vote(admin, inst.id, first.id, waiting.id, 'approve', 'Conforme')
    assert jury.adopt_all(admin, inst.id, first.id, 'Conforme') == {'adopted': 1}

    with pytest.raises(ValueError, match='jury_files_awaiting_marks'):
        jury.lock(admin, inst.id, first.id, first.row_version)
    first = jury.lock(admin, inst.id, first.id, first.row_version, 'Copies non rendues')
    assert runtime.jury_repo.get(inst.id, first.id).deferral_reason == 'Copies non rendues'
    jury.generate_minutes(admin, inst.id, first.id)

    exempt(waiting.id)  # the marks arrive late: the results of the others are still published
    grid = queries.grid(admin, inst.id, first.id)
    assert [s['student_id'] for s in grid['students']] == [complete.id] and waiting.matricule in grid['postponed'][0]
    assert queries.document(admin, inst.id, first.id, 'palmares').startswith(b'%PDF')
    jury.publish(admin, inst.id, first.id, first.row_version)

    second = new('Dossiers reportés')
    jury.add_member(admin, inst.id, second.id, admin, 'president')
    done = jury.evaluate_all(admin, inst.id, second.id, 'Cotes reçues')
    assert done == {'recorded': 1, 'skipped': [{'student_id': complete.id, 'reason': 'jury_already_passed'}]}
    assert [s['student_id'] for s in queries.board(admin, inst.id, second.id)['students']] == [waiting.id]
    jury.adopt_all(admin, inst.id, second.id, 'Conforme')
    assert jury.lock(admin, inst.id, second.id, second.row_version).deferral_reason is None


def test_marks_received_before_closing_must_be_judged():
    admin, inst, cohort, complete, waiting = classmates()
    exempt(complete.id)
    jury = runtime.jury_commands
    session = jury.create(admin, inst.id, cohort.id, cohort.academic_period_id, complete.curriculum_id, 'Session', 0, rules={'pass_mark': 10})
    jury.add_member(admin, inst.id, session.id, admin, 'president')
    jury.evaluate_all(admin, inst.id, session.id, 'Cotes officielles')
    jury.adopt_all(admin, inst.id, session.id, 'Conforme')
    exempt(waiting.id)
    with pytest.raises(ValueError, match='jury_outcome_stale_academic_evidence'):
        jury.lock(admin, inst.id, session.id, session.row_version, 'Copies non rendues')
