"""Pure domain rules of campus services."""
from datetime import UTC, datetime, timedelta

import pytest

from app.modules.campus_services.domain.model import CampusBooking
from app.modules.campus_services.domain.policies import alumni_opportunity, ensure_maintenance_transition_request

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def test_booking_is_limited_to_eight_hours():
    with pytest.raises(ValueError, match='campus_booking_window_invalid'):
        CampusBooking.request('b', 'i', resource_id='r', requested_by='u', purpose='TP',
                              starts_at=NOW + timedelta(days=1),
                              ends_at=NOW + timedelta(days=1, hours=9), now=NOW)


def test_closing_a_ticket_requires_a_resolution():
    with pytest.raises(ValueError, match='campus_maintenance_resolution_invalid'):
        ensure_maintenance_transition_request(1, 'resolve', 'ok')


def test_alumni_links_cannot_target_local_hosts():
    with pytest.raises(ValueError, match='alumni_opportunity_url_invalid'):
        alumni_opportunity('Stage', 'Une offre de stage', 'https://127.0.0.1/x')
