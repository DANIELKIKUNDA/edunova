"""Gradebook rules, tested on the domain alone: no database, no framework."""
from datetime import UTC, datetime, timedelta

import pytest

from app.modules.gradebook.domain.model import (
    ExamSession, ExamSessionState, Gradebook, GradebookState, MarkState, StudentMark,
)

NOW = datetime(2026, 12, 24, tzinfo=UTC)


def book():
    return Gradebook.create('g1', 'i1', 'o1', ' Algèbre ', 50, 'prof', NOW)


def component(g, existing=(), weight=100, kind='exam'):
    return g.new_component('c1', existing, title='Examen', kind=kind, weight_percent=weight,
                           max_score=20, source_assignment_id=None, now=NOW)


def test_opens_only_when_weights_total_100():
    g = book()
    with pytest.raises(ValueError, match='gradebook_weights_must_total_100'):
        g.open(1, [component(g, weight=60)], NOW)
    opened = g.open(1, [component(g)], NOW)
    assert (opened.state, opened.row_version, g.state) == (GradebookState.OPEN, 2, GradebookState.DRAFT)


def test_weights_never_exceed_100():
    g = book()
    with pytest.raises(ValueError, match='gradebook_weight_overflow'):
        component(g, existing=[component(g, weight=60)], weight=50)


def test_stale_version_cannot_change_state():
    g = book()
    with pytest.raises(ValueError, match='gradebook_concurrent_modification'):
        g.open(7, [component(g)], NOW)


@pytest.mark.parametrize('score,attendance,note,error', [
    (21, 'present', None, 'gradebook_invalid_score'),
    (None, 'present', None, 'gradebook_invalid_score'),
    (5, 'absent', None, 'gradebook_nonpresent_score_forbidden'),
    (None, 'exempt', '  ', 'gradebook_nonpresent_reason_required'),
])
def test_mark_rules(score, attendance, note, error):
    with pytest.raises(ValueError, match=error):
        StudentMark.record('m1', None, component(book()), 's1', score=score, attendance=attendance,
                           note=note, validate=True, source_ref=None, author='prof', now=NOW)


def test_new_mark_keeps_identity_across_corrections():
    c = component(book())
    args = dict(attendance='present', note=None, source_ref=None, author='prof', now=NOW)
    first = StudentMark.record('m1', None, c, 's1', score=12, validate=False, **args)
    second = StudentMark.record('m2', first, c, 's1', score=14, validate=True, **args)
    assert (second.id, second.row_version, first.state, second.state) == ('m1', 2, MarkState.DRAFT, MarkState.VALIDATED)


def test_exam_sessions_cannot_overlap_unless_cancelled():
    c = component(book())
    args = dict(kind='regular', starts_at=NOW, ends_at=NOW + timedelta(hours=2), room=None,
                instructions=None, created_by='prof', now=NOW)
    first = ExamSession.schedule('e1', c, [], **args)
    with pytest.raises(ValueError, match='gradebook_exam_session_overlap'):
        ExamSession.schedule('e2', c, [first], **args)
    cancelled = first.transition(1, 'cancelled', 'salle indisponible', NOW)
    assert cancelled.state == ExamSessionState.CANCELLED
    assert ExamSession.schedule('e2', c, [cancelled], **args).id == 'e2'


def test_recorded_canonical_results_block_retraction():
    from datetime import UTC, datetime

    import pytest

    from app.modules.gradebook.domain.model import Gradebook, GradebookState

    now = datetime(2026, 10, 8, tzinfo=UTC)
    published = Gradebook('g', 'i', 'o', 't', GradebookState.PUBLISHED, 50.0, 1, 'a', now, now)
    with pytest.raises(ValueError, match='gradebook_canonical_result_reversal_required'):
        published.retract(1, 'erreur', now, canonical_results_recorded=True)


def test_teachers_are_not_academic_staff():
    from app.modules.access_control.domain.catalog import DEFAULTS, Permission as P
    assert {P.MARKS_UNLOCK, P.MARKS_RETRACT} <= DEFAULTS['academic_admin'] - DEFAULTS['teacher']


def test_only_the_teacher_role_is_a_teacher():
    from app.modules.gradebook.domain.policies import is_teacher
    assert is_teacher('teacher') and not is_teacher('student')
