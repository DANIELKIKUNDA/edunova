import pytest

from app.modules.institutional_analytics.domain.policies import ensure_distinct_periods, snapshot_scope


def test_a_snapshot_is_bound_to_a_single_scope():
    assert snapshot_scope(None, None, None) == ('institution', None)
    with pytest.raises(ValueError, match='institutional_analytics_ambiguous_snapshot_scope'):
        snapshot_scope(None, 'cohort', 'offering')


def test_a_period_is_never_compared_with_itself():
    with pytest.raises(ValueError, match='institutional_intelligence_distinct_periods_required'):
        ensure_distinct_periods('p', 'p')
