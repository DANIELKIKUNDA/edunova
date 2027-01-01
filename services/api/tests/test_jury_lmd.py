"""LMD deliberation: compensation, eliminatory marks, honours, grid and honours list."""
from uuid import uuid4

import pytest

from marks import exempt
from app.modules.jury.domain.lmd import LmdRules, course_mark, ranked, transcript
from app.modules.jury.domain.model import JuryDecision
from app.runtime import runtime
from test_gradebook_jury_transaction import _locked_gradebook


def judge(rules, *courses, required=None):
    marks = [course_mark(rules, code=code, title=code, semester=semester, unit=unit, credits=credits, state=state,
                         percent=None if mark is None else mark * 5)
             for code, semester, unit, credits, mark, state in courses]
    return transcript(rules, marks, sum(c.credits for c in marks) if required is None else required)


def course(code, mark, unit='A', credits=5, semester=1, state=None):
    return code, semester, unit, credits, mark, state or ('validated' if mark and mark >= 10 else 'failed')


def test_a_weak_course_is_compensated_inside_its_unit_by_credit_weight():
    result = judge(LmdRules(), course('X', 13, credits=6), course('Y', 8, credits=4))
    assert result.average == 11
    assert result.semesters[0].units[0].outcome == 'compensated'
    assert (result.earned, result.decision) == (10, JuryDecision.PASS)


def test_a_weak_unit_is_compensated_by_the_semester_only_when_the_rule_allows_it():
    courses = [course('X', 14), course('Y', 8, unit='B')]
    assert judge(LmdRules(), *courses).earned == 10
    strict = judge(LmdRules(compensate_in_semester=False), *courses)
    assert (strict.earned, strict.decision) == (5, JuryDecision.RETAKE)
    assert [u.outcome for u in strict.semesters[0].units] == ['validated', 'failed']


def test_an_eliminatory_mark_is_never_compensated_and_passed_courses_are_kept():
    result = judge(LmdRules(eliminatory_mark=7), course('X', 18), course('Y', 6))
    assert result.average == 12 and result.earned == 5
    assert result.decision == JuryDecision.RETAKE and result.honour is None


def test_semesters_do_not_compensate_each_other():
    result = judge(LmdRules(), course('X', 16), course('Y', 8, semester=2))
    assert result.average == 12 and result.earned == 5


def test_only_the_chosen_semesters_are_judged():
    courses = [course('X', 14), course('Y', None, semester=2, state='enrolled')]
    first = judge(LmdRules(semesters=(1,)), *courses, required=5)
    assert (first.earned, first.decision) == (5, JuryDecision.PASS) and len(first.semesters) == 1
    assert judge(LmdRules(), *courses).decision == JuryDecision.DEFERRED


def test_a_missing_mark_defers_and_an_exemption_earns_credits_without_a_mark():
    assert judge(LmdRules(), course('X', 15), course('Y', None, state='enrolled')).decision == JuryDecision.DEFERRED
    exempted = judge(LmdRules(), course('X', 15), course('Y', None, state='exempted'))
    assert (exempted.average, exempted.earned, exempted.decision) == (15, 10, JuryDecision.PASS)


def test_the_average_shown_is_the_average_compared():
    result = judge(LmdRules(), course('X', 9.996))
    assert result.average == 10 and result.decision == JuryDecision.PASS


def test_honours_follow_the_chosen_scale_and_only_reward_success():
    assert judge(LmdRules(honours='bien'), course('X', 14.5)).honour == 'Bien'
    assert judge(LmdRules(honours='distinction'), course('X', 10)).honour == 'Satisfaction'
    assert judge(LmdRules(), course('X', 19)).honour is None


@pytest.mark.parametrize('bad', [{'pass_mark': 0}, {'pass_mark': 21}, {'eliminatory_mark': 12}, {'honours': 'x'}, {'semesters': [0]}])
def test_impossible_rules_are_refused(bad):
    with pytest.raises(ValueError, match='jury_'):
        LmdRules(**bad)


def test_equal_averages_share_a_rank():
    rows = [{'name': n, 'transcript': judge(LmdRules(), course('X', m))} for n, m in (('B', 12), ('A', 12), ('C', 15), ('D', 9))]
    assert [(r['name'], r['rank']) for r in ranked(rows)] == [('C', 1), ('A', 2), ('B', 2), ('D', 4)]


def test_whole_cohort_from_marks_to_honours_list():
    admin, inst, app, student, cohort, locked = _locked_gradebook('lmd' + uuid4().hex[:6])
    jury, queries = runtime.jury_commands, runtime.jury_queries
    exempt(student.id, runtime.academic_catalog_repo.courses(student.curriculum_id)[0].id)
    session = jury.create(admin, inst.id, cohort.id, cohort.academic_period_id, student.curriculum_id, 'Session 1', 0,
                          rules={'pass_mark': 10, 'honours': 'bien'})
    assert runtime.jury_repo.get(inst.id, session.id).rules == LmdRules(honours='bien')
    jury.add_member(admin, inst.id, session.id, admin, 'president')
    first = jury.evaluate_all(admin, inst.id, session.id, 'Avant publication des cotes')
    assert first == {'recorded': 1, 'skipped': []}
    assert jury.adopt_all(admin, inst.id, session.id, 'Conforme') == {'adopted': 0}  # nothing to judge yet

    runtime.gradebook_commands.publish(admin, inst.id, locked.id, locked.row_version)
    with pytest.raises(ValueError, match='stale_academic_evidence'):
        jury.lock(admin, inst.id, session.id, session.row_version)
    assert jury.evaluate_all(admin, inst.id, session.id, 'Cotes publiées')['recorded'] == 1
    assert jury.evaluate_all(admin, inst.id, session.id, 'Cotes publiées')['recorded'] == 0
    assert not runtime.jury_repo.votes(session.id, student.id)

    grid = queries.grid(admin, inst.id, session.id)
    assert grid['students'][0]['transcript'].average == 15 and grid['students'][0]['rank'] == 1
    assert queries.document(admin, inst.id, session.id, 'grille').startswith(b'%PDF')
    with pytest.raises(ValueError, match='jury_session_not_locked'):
        queries.document(admin, inst.id, session.id, 'palmares')

    assert jury.adopt_all(admin, inst.id, session.id, 'Conforme') == {'adopted': 1}
    assert jury.adopt_all(admin, inst.id, session.id, 'Conforme') == {'adopted': 0}
    jury.lock(admin, inst.id, session.id, session.row_version)
    assert queries.document(admin, inst.id, session.id, 'palmares').startswith(b'%PDF')
    assert runtime.jury_repo.outcome(session.id, student.id).average == 15
    for read in (queries.grid, lambda *a: queries.document(*a, 'grille')):
        with pytest.raises(PermissionError):
            read(app.account_id, inst.id, session.id)


def test_a_session_without_rules_keeps_its_former_behaviour():
    admin, inst, _, student, cohort, _ = _locked_gradebook('old' + uuid4().hex[:6])
    session = runtime.jury_commands.create(admin, inst.id, cohort.id, cohort.academic_period_id,
                                           student.curriculum_id, 'Crédits seuls', 0)
    with pytest.raises(ValueError, match='jury_session_without_lmd_rules'):
        runtime.jury_queries.grid(admin, inst.id, session.id)
