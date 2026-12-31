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


def test_a_settled_payment_is_never_downgraded_or_revived():
    from app.modules.commerce.domain.model import (
        PaymentState, reversal_already_settled, success_already_settled, terminal_event_applies)
    assert success_already_settled("succeeded") and not success_already_settled(PaymentState.FAILED)
    with pytest.raises(ValueError, match="reversed_payment_cannot_succeed"):
        success_already_settled("reversed")
    with pytest.raises(ValueError, match="only succeeded payment can be reversed"):
        reversal_already_settled("pending")
    assert not terminal_event_applies("succeeded") and terminal_event_applies("pending")


def test_reserved_ai_credits_go_back_where_they_came_from():
    from app.modules.commerce.domain.model import AiWallet
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    wallet = AiWallet("a", included_balance=2, purchased_balance=3)
    assert wallet.reserve(4, now) == (2, 2)
    wallet.release(2, 2, now)
    assert (wallet.included_balance, wallet.purchased_balance) == (2, 3)
    with pytest.raises(ValueError, match="insufficient_ai_credits"):
        AiWallet.ensure_can_spend(None, 1)


def test_suspended_licences_are_not_extended():
    from types import SimpleNamespace
    with pytest.raises(ValueError, match="license_suspended_or_canceled"):
        CampusLicense.ensure_extendable(SimpleNamespace(state="suspended"))


def test_partner_share_is_rounded_down():
    from app.modules.commerce.domain.commercial import partner_share_amount
    assert partner_share_amount(999, 2500) == 249
    from app.modules.access_control.domain.catalog import DEFAULTS, Permission as P
    assert P.SETTINGS_LICENSE in DEFAULTS['rector'] - DEFAULTS['academic_admin']


def test_idempotency_key_needs_eight_characters():
    from app.modules.commerce.domain.payment_policy import has_usable_idempotency_key
    assert has_usable_idempotency_key('12345678')
    assert not has_usable_idempotency_key('1234567') and not has_usable_idempotency_key(None)


def test_provider_states_product_kinds_order_states_and_seats():
    from types import SimpleNamespace
    from app.modules.commerce.domain.combined_access import holds_campus_seat
    from app.modules.commerce.domain.model import (
        Money, PaymentState, Plan, is_cancellation, is_expiry, is_failure, is_reversal, is_success)
    for decide, state in ((is_success, PaymentState.SUCCEEDED), (is_reversal, PaymentState.REVERSED),
                          (is_failure, PaymentState.FAILED), (is_cancellation, PaymentState.CANCELED),
                          (is_expiry, PaymentState.EXPIRED)):
        assert [s for s in PaymentState if decide(s)] == [state]
    plan = Plan("p", "P", Money(1))
    assert plan.is_subscription and not plan.is_ai_pack
    assert Plan("a", "A", Money(1), kind="ai_pack", duration_days=0).is_ai_pack
    assert CampusPaidOrder.is_paid.fget(SimpleNamespace(status="succeeded"))
    assert not CampusPaidOrder.is_pending.fget(SimpleNamespace(status="paid_review"))
    assert holds_campus_seat("student") and not holds_campus_seat("teacher")
