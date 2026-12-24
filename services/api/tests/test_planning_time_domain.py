"""Decisions of the planning domain."""


# --- business values held by the domain
from app.modules.planning.domain.model import is_time_range_within_day, minute_of_day

def test_time_range_stays_within_a_day():
    assert minute_of_day(8, 30) == 510
    assert is_time_range_within_day(0, 1440)
    assert not is_time_range_within_day(10, 10) and not is_time_range_within_day(0, 1441)
