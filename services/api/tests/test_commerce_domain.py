"""Pure tests of the commerce rules."""
from datetime import datetime, timezone

import pytest

from app.modules.commerce.domain.campus_offer import CampusOffer
from app.modules.commerce.domain.campus_order import CampusPaidOrder
from app.modules.commerce.domain.commercial import CampusLicense


def test_a_paid_licence_cannot_be_granted_without_a_verified_payment():
    with pytest.raises(ValueError, match="verified_payment_required_for_paid_campus_license"):
        CampusLicense.ensure_complimentary(1)


def test_licence_seats_must_be_a_real_integer():
    with pytest.raises(ValueError, match="invalid_license_seats"):
        CampusLicense.ensure_valid_terms(seats=True, price_cdf=0, duration_days=30, grace_days=0,
                                         plan_code="campus")


def test_an_offer_revision_follows_the_previous_one():
    offer = CampusOffer("campus", "Campus", 100, 10, 30, 0, True, 3)
    offer.ensure_succeeds(2)
    with pytest.raises(ValueError, match="campus_offer_revision_conflict"):
        offer.ensure_succeeds(3)


def test_a_checkout_needs_a_usable_idempotency_key():
    with pytest.raises(ValueError, match="invalid_idempotency_key"):
        CampusPaidOrder.ensure_checkout_request("short", "0990000000")
