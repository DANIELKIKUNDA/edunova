import pytest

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
