"""Exam rules, tested on the domain alone."""
from datetime import UTC, datetime, timedelta

import pytest

from app.modules.assessment.domain.model import (
    AttemptState, ExamAttempt, ExamBlueprint, ExamQuestion, QuestionType,
)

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
    a = attempt().with_answer('q1', ('A', 'B'), False, 1).with_answer('q2', ('A',), False, 2)
    closed, result = a.grade(blueprint(), {'q1': question('q1', ('B', 'A'), points=3),
                                           'q2': question('q2', ('A', 'C'))}, NOW)
    assert (result.earned, result.possible, result.percent, result.passed) == (3, 4, 75, True)
    assert closed.state == AttemptState.GRADED
    with pytest.raises(ValueError, match='attempt_closed'):
        closed.with_answer('q1', ('C',), False, closed.row_version)


def test_a_foreign_question_aborts_grading():
    with pytest.raises(ValueError, match='assessment_invalid_grading_source'):
        attempt().grade(blueprint(), {'q1': question('q1', ('A',), course='autre'),
                                      'q2': question('q2', ('A',))}, NOW)
