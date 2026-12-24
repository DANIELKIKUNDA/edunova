"""Exam rules, tested on the domain alone."""
from datetime import UTC, datetime, timedelta

import pytest

from app.modules.assessment.domain.model import (
    AttemptState, ExamAttempt, ExamBlueprint, ExamQuestion, QuestionType,
)
from types import SimpleNamespace

from app.modules.assessment.domain.model import ensure_attempt_finalizable, ensure_result_recordable
from app.modules.assessment.domain.score_integrity import ensure_auto_sum_evidence

NOW = datetime(2026, 12, 24, tzinfo=UTC)


def question(qid, correct, points=1, course='c1'):
    return ExamQuestion(qid, 'b', course, None, QuestionType.MULTIPLE, '?', ('A', 'B', 'C'), correct,
                        '', (), 'x', points=points)


def blueprint():
    return ExamBlueprint.create('bp', 'Interrogation', 'c1', 30, 2, 60, True, None, 0)


def attempt():
    return ExamAttempt('a', 's1', 'bp', ('q1', 'q2'), NOW, NOW + timedelta(minutes=30))


def test_bloom_distribution_must_total_100():
    with pytest.raises(ValueError, match='bloom_distribution_must_equal_100'):
        ExamBlueprint.create('bp', 't', 'c1', 30, 2, 60, True, {'apply': 40}, 0)


def test_grading_is_all_or_nothing_per_question():
    a = attempt().with_answer('q1', ('A', 'B'), False, 1, NOW).with_answer('q2', ('A',), False, 2, NOW)
    closed, result = a.grade(blueprint(), {'q1': question('q1', ('B', 'A'), points=3),
                                           'q2': question('q2', ('A', 'C'))}, NOW)
    assert (result.earned, result.possible, result.percent, result.passed) == (3, 4, 75, True)
    assert closed.state == AttemptState.GRADED
    with pytest.raises(ValueError, match='attempt_closed'):
        closed.with_answer('q1', ('C',), False, closed.row_version, NOW)


def test_a_foreign_question_aborts_grading():
    with pytest.raises(ValueError, match='assessment_invalid_grading_source'):
        attempt().grade(blueprint(), {'q1': question('q1', ('A',), course='autre'),
                                      'q2': question('q2', ('A',))}, NOW)


def test_no_answer_after_time_is_up_but_saved_answers_are_graded():
    end = NOW + timedelta(minutes=30)
    a = attempt().with_answer('q1', ('A',), False, 1, end + timedelta(seconds=30))
    with pytest.raises(ValueError, match='attempt_expired'):
        a.with_answer('q2', ('A',), False, 2, end + timedelta(seconds=31))
    _, result = a.grade(blueprint(), {'q1': question('q1', ('A',)), 'q2': question('q2', ('A',))},
                        end + timedelta(hours=1))
    assert result.percent == 50


def test_an_exam_needs_as_many_questions_as_planned():
    planned = ExamBlueprint('b', 't', 'c1', 60, 2)
    with pytest.raises(ValueError, match='insufficient_approved_questions'):
        planned.ensure_enough_questions([question('q1', ('a',))])


def _rows(**stored):
    previous = SimpleNamespace(**{**dict(state='active', account_id='u', blueprint_id='b', row_version=1,
                                          question_ids=['q'], started_at=NOW.replace(tzinfo=None)), **stored})
    graded = SimpleNamespace(account_id='u', blueprint_id='b', row_version=2, question_ids=('q',),
                             state=AttemptState.GRADED, submitted_at=NOW)
    return previous, graded


def test_only_the_next_version_of_an_active_attempt_is_finalized():
    ensure_attempt_finalizable(*_rows(), lambda: False)
    for stored in ({'state': 'graded'}, {'row_version': 2}, {'account_id': 'x'}, {'question_ids': ['z']}):
        with pytest.raises(ValueError, match='assessment_finalization_conflict'):
            ensure_attempt_finalizable(*_rows(**stored), lambda: pytest.fail('asked too early'))
    with pytest.raises(ValueError, match='assessment_finalization_conflict'):
        ensure_attempt_finalizable(*_rows(), lambda: True)


def test_a_grade_is_never_rewritten():
    ensure_result_recordable(SimpleNamespace(state='graded'), lambda: False)
    for stored, graded in ((None, False), (SimpleNamespace(state='active'), False), (SimpleNamespace(state='graded'), True)):
        with pytest.raises(ValueError, match='assessment_finalization_conflict'):
            ensure_result_recordable(stored, lambda: graded)


def test_a_grade_needs_complete_evidence():
    with pytest.raises(ValueError, match='assessment_auto_sum_integrity_required'):
        ensure_auto_sum_evidence(SimpleNamespace(attempt_id='a'), None, {}, None)


# --- business values held by the domain
from app.modules.assessment.domain.model import BloomLevel
from app.modules.assessment.domain.quality import (
    assess_question_quality, clamp_difficulty, imported_difficulty, infer_bloom_level)

def test_quality_score_loses_points_per_gap():
    report = assess_question_quality('short', 'court', [], ['x'], '', (), 'remember', '')
    assert report.score == 100 - 25 - 20 - 15 - 10
    assert report.blocking_issues == ('stem_too_short', 'learning_objective_missing', 'source_pages_missing')


def test_bloom_inference_and_difficulty():
    assert infer_bloom_level('Analyser le circuit') == (BloomLevel.ANALYZE, 85)
    assert infer_bloom_level('Le circuit') == (BloomLevel.REMEMBER, 55)
    assert [imported_difficulty(level) for level in BloomLevel] == [1, 1, 2, 2, 3, 3]
    assert clamp_difficulty(0) == 1 and clamp_difficulty(9) == 5
