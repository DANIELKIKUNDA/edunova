"""Block C: proofs for remediation, student success, study planning, analytics and assignments."""
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace as Obj

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.modules.institutional_analytics.domain.projection import complete_results
from app.modules.remediation.domain.diagnosis import remediation_steps, severity_of
from app.modules.remediation.domain.model import RemediationPath, RemediationStepType, TutorIntervention
from app.modules.student_success.domain.policies import reassessment_outcome
from app.modules.study_orchestration.domain.model import PlanItemState


def test_zero_accuracy_is_the_worst_case_not_the_expected_one():
    assert severity_of(0, 0, 1) == 70
    assert severity_of(0, None, 1) == 0


def test_the_practice_step_announces_the_bar_that_is_applied():
    step = next(s for s in remediation_steps('apply', TutorIntervention.FADING)
                if s.kind == RemediationStepType.PRACTICE)
    assert '≥75 %' in step.success_criterion


def test_a_retention_check_waits_for_its_review_date():
    from test_remediation_lot19 import N, svc
    clock = [N]
    s = svc()
    s.now = lambda: clock[0]
    p = s.create_path('u', s.diagnose('u')[0].id)
    p = s.record_practice('u', p.id, 85, 0, p.row_version, True)
    s.verify('u', p.id, 85, p.row_version)
    closed = s.repo.ps[p.id]
    with pytest.raises(ValueError, match='retention_not_due'):
        s.retention_check('u', p.id, 90, closed.row_version)
    assert s.repo.ps[p.id] == closed
    clock[0] = closed.next_review_at
    assert s.retention_check('u', p.id, 90, closed.row_version)['retained']


def test_the_sql_path_keeps_an_aware_review_date(tmp_path):
    from app.modules.remediation.infrastructure.sqlalchemy_repo import PathRow, SqlAlchemyRemediationRepository
    engine = create_engine(f'sqlite:///{tmp_path / "r.db"}')
    PathRow.__table__.create(engine)
    repo = SqlAlchemyRemediationRepository(sessionmaker(bind=engine))
    now = datetime(2026, 9, 24, tzinfo=UTC)
    repo.save_path(RemediationPath('p', 'u', 'm', 'c', None, (), 0, 'completed', 50, 90, now, now, next_review_at=now))
    repo.path('u', 'p').ensure_retention_due(now)


@pytest.mark.parametrize('results, total', [([object()], 0), ([], 4)])
def test_nothing_comparable_is_not_called_stable(results, total):
    earlier = Obj(published_results=0, failed_results=0, attendance_records=0, attendance_rate=None) if results \
        else Obj(published_results=2, failed_results=1, attendance_records=0, attendance_rate=None)
    assert reassessment_outcome([earlier], results, 0, total, 90.0 if total else None) == 'insufficient'


@pytest.mark.parametrize('target', ['planned', 'superseded'])
def test_an_item_only_moves_to_done_or_skipped(target):
    from test_study_orchestration_lot17 import svc
    s = svc()
    item = s.generate_day('u', date(2026, 9, 24)).items[0]
    with pytest.raises(ValueError, match='invalid_transition'):
        s.transition('u', item.id, target, 1)


def test_only_a_forced_generation_replaces_an_existing_plan():
    from test_study_orchestration_lot17 import R, svc
    r = R()
    s = svc(r)
    day = date(2026, 9, 24)
    first = s.generate_day('u', day)
    s.transition('u', first.items[0].id, 'done', 1)
    kept = s.generate_day('u', day)
    assert [i.id for i in kept.items] == [i.id for i in first.items]
    assert kept.items[0].state == PlanItemState.DONE
    assert kept.planned_minutes == sum(i.minutes for i in first.items[1:])
    assert not {i.id for i in s.generate_day('u', day, True).items} & {i.id for i in first.items}


def test_an_absence_without_score_counts_as_zero():
    parts = [Obj(id='a', max_score=20, weight_percent=100)]
    marks = {'s': {'a': Obj(score=None, attendance='absent')},
             'j': {'a': Obj(score=None, attendance='justified_absence')},
             'w': {'a': Obj(score=None, attendance='present')}}
    assert complete_results(marks, parts, 50) == [('s', 0.0, False)]


def test_signals_need_the_same_observed_population_as_findings():
    from test_phase15_legacy_surface_closure import _add_students, seed
    cs, _, _, _, _, ia, i, _, co, off = seed()
    _add_students(cs, i.id, co.id, 'a2', 'a3', 'a4', 'a5')
    real = ia.repo.snapshot

    def partly_observed(*args, **kwargs):
        data = real(*args, **kwargs)
        data['attendance'] = {**data['attendance'], 'records': 6, 'attendance_rate': 50.0}
        data['_metric_contributors'] = {**data['_metric_contributors'], 'attendance.attendance_rate': 3}
        data['_source_integrity'] = {**data['_source_integrity'], 'attendance.attendance_rate': True}
        return data

    ia.repo.snapshot = partly_observed
    assert ia.dashboard('owner', i.id, offering_id=off.id)['attendance']['attendance_rate'] == 50.0
    assert ia.decision_brief('owner', i.id, offering_id=off.id)['findings'] == []
    assert ia.signals('owner', i.id, offering_id=off.id) == ()


def test_an_out_of_range_ai_score_is_refused_whatever_the_grader():
    from test_tp_end_to_end import published_tp, setup
    s, _, i, o, clock, *_ = setup()
    a = published_tp(s, i, o, clock)
    sub = s.submit('ana', i.id, a.id, text_content='réponse')
    for score in (50, -1, float('nan')):
        s.ai_grader = Obj(grade=lambda **kw: {'score': score})
        with pytest.raises(ValueError, match='assignment_ai_score_out_of_range'):
            s.ai_propose_grade('teach', i.id, sub.id)
    assert s.repo.grade_for_submission(sub.id) is None


def test_resubmission_on_sql_keeps_both_attempts(tmp_path):
    from app.modules.assignments.infrastructure.sqlalchemy_repo import SqlAlchemyAssignmentRepository
    from app.shared.infrastructure.database import Base
    from test_tp_end_to_end import published_tp, setup
    s, _, i, o, clock, *_ = setup()
    engine = create_engine(f'sqlite:///{tmp_path / "a.db"}')
    Base.metadata.create_all(engine, tables=[t for n, t in Base.metadata.tables.items()
                                             if n.startswith(('assignment_', 'campus_assignments'))])
    repo = SqlAlchemyAssignmentRepository(sessionmaker(bind=engine))
    s.repo = repo
    a = published_tp(s, i, o, clock, max_attempts=2)
    first = s.submit('ana', i.id, a.id, text_content='un')
    s.validate_grade('teach', i.id, first.id, final_score=4)
    second = s.submit('ana', i.id, a.id, text_content='deux')
    assert [x.attempt_no for x in repo.submissions_for_student(a.id, 'ana')] == [1, 2]
    s.validate_grade('teach', i.id, second.id, final_score=8)
