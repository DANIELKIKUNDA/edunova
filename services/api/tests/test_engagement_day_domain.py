from app.modules.engagement.domain.model import EngagementDay


def test_a_day_s_counters_never_go_down():
    merged = EngagementDay("2026-12-24", 10, 0, 5, 0).merged_with(EngagementDay("2026-12-24", 3, 2, 9, 0))
    assert merged == EngagementDay("2026-12-24", 10, 2, 9, 0)
