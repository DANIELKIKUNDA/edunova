from datetime import UTC, datetime

import pytest

from app.modules.study_orchestration.domain.model import BusyBlock, PlannerPreferences

NOW = datetime(2026, 1, 5, 12, tzinfo=UTC)


def test_study_window_must_be_ordered():
    with pytest.raises(ValueError, match="invalid_planner_preferences"):
        PlannerPreferences("a", preferred_start_hour=22, preferred_end_hour=18).ensure_within_bounds()


def test_busy_block_has_a_duration():
    with pytest.raises(ValueError, match="invalid_busy_block"):
        BusyBlock.declare("b", "a", NOW, NOW, "x", "manual")


# --- business values held by the domain
from datetime import UTC, date, datetime

from app.modules.study_orchestration.domain.model import PlannerPreferences
from app.modules.study_orchestration.domain.planning import free_slots, replan_horizon

def test_window_weekend_and_horizon():
    preferences = PlannerPreferences('a', preferred_start_hour=20, preferred_end_hour=24, weekend_enabled=False)
    assert not preferences.allows_day(date(2026, 12, 26)) and preferences.allows_day(date(2026, 12, 24))
    assert free_slots(preferences, date(2026, 12, 24), (), UTC) == [
        (datetime(2026, 12, 24, 20, tzinfo=UTC), datetime(2026, 12, 25, tzinfo=UTC))]
    assert (replan_horizon(0), replan_horizon(30)) == (1, 14)


def test_only_planned_items_count_as_planned():
    from datetime import date
    from app.modules.study_orchestration.domain.model import PlanItemState, PlanSource, StudyPlanItem

    def item(state):
        return StudyPlanItem("i", "a", date(2026, 1, 5), NOW, NOW, "c", None, "x", "l", PlanSource.MANUAL, 1, "r", "o", state)

    assert item(PlanItemState.PLANNED).is_planned and not item(PlanItemState.DONE).is_planned
