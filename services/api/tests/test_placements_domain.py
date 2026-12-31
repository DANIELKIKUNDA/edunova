from datetime import UTC, datetime

import pytest

from app.modules.placements.domain.model import Placement, PlacementState

NOW = datetime(2026, 10, 8, tzinfo=UTC)


def placement(state):
    return Placement('p', 'i', 's', 'r', 'Hôpital', 'sup', '2026-10-01', '2026-12-01', state, 1, NOW, NOW)


def test_placement_cannot_skip_approval():
    with pytest.raises(ValueError, match='placement_invalid_transition'):
        placement(PlacementState.PROPOSED).transition('active', 1, 'raison', NOW)


def test_log_stays_inside_the_placement_dates():
    with pytest.raises(ValueError, match='placement_log_outside_dates'):
        placement(PlacementState.ACTIVE).log_activity('l', '2027-01-01', 'Visite', NOW)


def test_placements_staff_are_the_academic_officers():
    from app.modules.access_control.domain.catalog import DEFAULTS, Permission as P
    assert P.PLACEMENTS_CREATE in DEFAULTS['academic_admin'] - DEFAULTS['admin']
