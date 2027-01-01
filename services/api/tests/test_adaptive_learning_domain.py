"""Pure tests of the adaptive learning rules."""
from types import SimpleNamespace

from app.modules.adaptive_learning.domain.policies import (
    chapter_decision, chapter_mastery, knowledge_gap, readiness_score)


def progress(**over):
    values = dict(course_id="c", chapter_id="h", stage=SimpleNamespace(value="mastered"), completion_ratio=1,
                  accuracy=1, total_answers=5, practice_attempts=1, assessment_attempts=1)
    values.update(over)
    return SimpleNamespace(**values)


def test_an_unassessed_chapter_is_not_penalised_for_missing_accuracy():
    assert chapter_mastery(progress(total_answers=0)) == 100
    assert chapter_mastery(progress(accuracy=0)) == 65.0


def test_errors_come_before_due_cards():
    assert chapter_decision(progress(), 1, 1).action == "error_repair"
    assert chapter_decision(progress(), 0, 1).action == "spaced_review"


def test_a_gap_is_reported_from_severity_twenty():
    assert knowledge_gap(progress(practice_attempts=0), 0) is None
    assert knowledge_gap(progress(assessment_attempts=0), 0).severity == 20


def test_debt_penalties_are_capped():
    assert readiness_score(100, 100, 1000, 1000) == 50
