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


def test_library_circulation_follows_the_tenant_policy():
    from app.modules.campus_services.domain.physical_library import PhysicalLibraryPolicy
    policy = PhysicalLibraryPolicy('i')
    assert policy.due_date(NOW) == NOW + timedelta(days=21)
    policy.ensure_borrow_quota_left(2)
    with pytest.raises(ValueError, match='campus_library_borrower_quota_exceeded'):
        policy.ensure_borrow_quota_left(3)
    with pytest.raises(ValueError, match='campus_library_loan_overdue_no_renewal'):
        policy.ensure_loan_renewable(NOW, 2, NOW)
    with pytest.raises(ValueError, match='campus_library_renewal_limit_reached'):
        policy.ensure_loan_renewable(NOW + timedelta(days=1), 2, NOW)


def test_slot_questions_stop_at_the_first_conflict():
    from app.modules.campus_services.domain.policies import ensure_slot_is_free
    asked = []
    with pytest.raises(ValueError, match='campus_resource_academic_conflict'):
        ensure_slot_is_free(lambda: False, lambda: True, lambda: asked.append('teaching'))
    assert not asked


def test_full_event_refuses_a_registration():
    from app.modules.campus_services.domain.policies import ensure_seat_left
    ensure_seat_left(1, 2)
    with pytest.raises(ValueError, match='campus_event_capacity_conflict'):
        ensure_seat_left(2, 2)


def test_auditors_read_everything_and_change_nothing():
    from app.modules.access_control.domain.catalog import CATALOG, DEFAULTS, Permission as P
    from app.modules.campus_services.domain.policies import is_read_only
    assert P.LIBRARY_LOANS_ALL in DEFAULTS['auditor'] - DEFAULTS['faculty_admin'] and is_read_only('auditor')
    assert not {i.code for i in CATALOG if i.writes} & DEFAULTS['auditor']


def test_alerts_follow_their_windows():
    from app.modules.campus_services.domain.policies import event_is_soon, loan_alert_kind
    assert loan_alert_kind(NOW, NOW) == 'library_overdue'
    assert loan_alert_kind(NOW + timedelta(days=3), NOW) == 'library_due'
    assert loan_alert_kind(NOW + timedelta(days=4), NOW) is None
    assert event_is_soon(NOW + timedelta(hours=24), NOW) and not event_is_soon(NOW, NOW)


def test_alumni_and_event_predicates():
    from app.modules.campus_services.domain.policies import (holds_active_membership, is_cancelled_event,
        is_event_kind, is_verified_alumni)
    assert holds_active_membership('active') and not holds_active_membership('suspended')
    assert is_verified_alumni('verified') and not is_verified_alumni('pending')
    assert is_event_kind('event') and not is_event_kind('exam')
    assert is_cancelled_event('cancelled') and not is_cancelled_event('scheduled')
