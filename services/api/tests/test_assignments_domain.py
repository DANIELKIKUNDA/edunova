from datetime import UTC, datetime, timedelta

import pytest

from app.modules.assignments.domain.model import Assignment
from app.modules.assignments.domain.model import ensure_proposed_score_in_range, proposal_confidence, proposal_criteria

NOW = datetime(2026, 10, 8, tzinfo=UTC)


def assignment():
    return Assignment.create('a', 'i', 'o', title='TP', instructions='', kind='individual', opens_at=None,
                             due_at=NOW, closes_at=NOW, max_attempts=1, max_score=20,
                             created_by='t', now=NOW).publish(1, (), NOW)


def test_no_file_is_accepted_once_the_work_is_closed():
    later = NOW + timedelta(days=1)
    with pytest.raises(ValueError, match='assignment_not_open'):
        assignment().ensure_can_receive_file('s', 0, lambda: (), later)
    assignment().ensure_can_receive_file('s', 0, lambda: (), NOW)


def test_an_ai_score_outside_the_scale_is_refused():
    ensure_proposed_score_in_range(20, 20)
    for score in (-1, 21, float('nan')):
        with pytest.raises(ValueError, match='assignment_ai_score_out_of_range'):
            ensure_proposed_score_in_range(score, 20)


def test_an_ai_proposal_is_bounded_by_the_rubric():
    assert [proposal_confidence(v) for v in (None, 'x', 2, -1)] == [None, None, 1.0, 0.0]
    items = [{'label': 'Method', 'points': '3.456'}, {'label': 'Invented', 'points': 1}, {'label': 'Method'}, 'x']
    assert proposal_criteria(items, ['Method']) == [{'label': 'Method', 'points': 3.46}]


# --- business values held by the domain
from types import SimpleNamespace

from app.modules.assignments.domain.model import (
    is_learner, manages_every_course, similarity_score, similarity_tokens, teaches_course)

def test_who_acts_on_a_course():
    assert manages_every_course('faculty_admin') and not manages_every_course('teacher')
    assert teaches_course('teacher', SimpleNamespace(active=True))
    assert not teaches_course('teacher', SimpleNamespace(active=False))
    assert is_learner('student') and not is_learner('teacher')


def test_similarity_ignores_short_words():
    assert similarity_tokens('La loi, de Ohm!') == {'loi', 'ohm'}
    assert similarity_score({'loi', 'ohm'}, {'ohm'}) == 0.5


def test_results_and_offering_predicates():
    from dataclasses import replace
    from app.modules.assignments.domain.model import AssignmentState, is_offering_available

    assert replace(assignment(), state=AssignmentState.GRADING).is_in_grading
    assert replace(assignment(), state=AssignmentState.RESULTS_PUBLISHED).has_published_results
    assert not assignment().has_published_results
    assert is_offering_available('published') and not is_offering_available('draft')
