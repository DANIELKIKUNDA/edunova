import pytest

from app.modules.institutional_analytics.domain.governance import (
    complement_is_safe, period_comparison_is_safe, watch_signals)
from app.modules.institutional_analytics.domain.policies import ensure_distinct_periods, snapshot_scope
from app.modules.institutional_analytics.domain.policies import ensure_archive_proof
from app.modules.institutional_analytics.domain.projection import complete_results, peer_overlap_discloses


def test_a_snapshot_is_bound_to_a_single_scope():
    assert snapshot_scope(None, None, None) == ('institution', None)
    with pytest.raises(ValueError, match='institutional_analytics_ambiguous_snapshot_scope'):
        snapshot_scope(None, 'cohort', 'offering')


def test_a_period_is_never_compared_with_itself():
    with pytest.raises(ValueError, match='institutional_intelligence_distinct_periods_required'):
        ensure_distinct_periods('p', 'p')


def test_an_archive_needs_its_population_proof():
    ensure_archive_proof(3, None)
    with pytest.raises(ValueError, match='institutional_analytics_v4_proof_required'):
        ensure_archive_proof(4, None)


def test_a_peer_cohort_differing_by_one_or_two_people_blocks_release():
    assert peer_overlap_discloses(30, 10, [(9, 9)])
    assert not peer_overlap_discloses(30, 10, [(7, 7)])
    assert peer_overlap_discloses(30, 31, [])


def test_only_complete_gradebooks_count():
    from types import SimpleNamespace as Obj
    parts = [Obj(id='a', max_score=20, weight_percent=50), Obj(id='b', max_score=20, weight_percent=50)]
    mark = Obj(score=10, attendance='present')
    assert complete_results({'s': {'a': mark, 'b': mark}, 't': {'a': mark}}, parts, 50) == [('s', 50.0, True)]


def test_the_auditor_never_archives():
    from app.modules.access_control.domain.catalog import DEFAULTS, Permission as P
    assert P.ANALYTICS_ARCHIVE in DEFAULTS['rector'] - DEFAULTS['auditor']


def test_a_small_complement_is_not_releasable():
    assert complement_is_safe(10, 10) and complement_is_safe(13, 10)
    assert not complement_is_safe(12, 10)


def test_a_rate_under_its_floor_calls_for_review():
    data = {'attendance': {'attendance_rate': 74}, 'assignments': {'submission_rate': 70},
            'results': {'pass_rate': None}, 'teaching': {'completion_rate': 90}}
    assert [s.kind.value for s in watch_signals(data, 'i')] == ['attendance']


def test_periods_need_five_disjoint_learners_each():
    assert period_comparison_is_safe(5, 5, 0)
    assert not period_comparison_is_safe(4, 5, 0) and not period_comparison_is_safe(5, 5, 1)


def test_only_released_statuses_show_figures():
    from app.modules.institutional_analytics.domain.governance import (
        is_disclosure_eligible, is_metric_available, is_releasable_archive)
    assert is_metric_available('available') and not is_metric_available('suppressed_small_population')
    assert is_disclosure_eligible('eligible') and not is_disclosure_eligible('insufficient_population')
    assert is_releasable_archive('governed_current_archive')
    assert not is_releasable_archive('historical_temporal_suppressed')
