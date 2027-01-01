"""Assignment rules, tested on the domain alone."""
from datetime import UTC, datetime, timedelta

import pytest

from app.modules.assignments.domain.model import Assignment, AssignmentState, SubmissionState

NOW = datetime(2026, 12, 24, tzinfo=UTC)


def tp(**changes):
    values = dict(title='TP 1', instructions='', kind='individual', opens_at=None,
                  due_at=NOW + timedelta(days=1), closes_at=NOW + timedelta(days=2),
                  max_attempts=1, max_score=20, created_by='prof', now=NOW) | changes
    return Assignment.create('a1', 'i1', 'o1', **values)


def test_dates_must_be_coherent():
    with pytest.raises(ValueError, match='assignment_invalid_dates'):
        tp(closes_at=NOW)


def test_rubric_total_must_match_the_maximum():
    draft = tp()
    criterion = draft.new_criterion('c1', 1, label='Méthode', description='', max_points=10, now=NOW)
    with pytest.raises(ValueError, match='assignment_rubric_total_mismatch'):
        draft.publish(1, [criterion], NOW)
    assert draft.publish(1, [], NOW).state == AssignmentState.PUBLISHED


def test_closed_work_needs_a_live_reopening():
    published = tp().publish(1, [], NOW)
    after = NOW + timedelta(days=3)
    with pytest.raises(ValueError, match='assignment_closed'):
        published.ensure_submission_window('s1', None, [], after)
    grant = published.new_reopening('r1', until=after + timedelta(hours=1), reason='maladie',
                                    student_account_id='s1', group_key=None, granted_by='prof', now=after)
    published.ensure_submission_window('s1', None, [grant], after)
    with pytest.raises(ValueError, match='assignment_closed'):
        published.ensure_submission_window('s2', None, [grant], after)


def test_late_and_attempt_limit():
    published = tp().publish(1, [], NOW)
    args = dict(group_key=None, text_content='ma réponse', attachment_refs=())
    late = published.new_submission('s', 's1', previous_attempts=0, now=NOW + timedelta(days=1, hours=1), **args)
    assert late.state == SubmissionState.LATE
    with pytest.raises(ValueError, match='assignment_attempt_limit'):
        published.new_submission('s', 's1', previous_attempts=1, now=NOW, **args)


def test_automatic_correction_leaves_open_answers_to_the_teacher():
    draft = tp()
    args = dict(prompt='?', points=2, tolerance=0.1, now=NOW)
    numeric = draft.new_auto_item('q', kind='numeric', expected_answer='3.14', **args)
    open_item = draft.new_auto_item('q2', kind='open', expected_answer='libre', **args)
    assert numeric.accepts('3.2', None) is True
    assert numeric.accepts('abc', None) is False
    assert open_item.accepts('texte', None) is None
