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
