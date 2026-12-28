"""Campus paid checkout: verified provider event -> atomic, single licence grant.

A provider reference alone is never evidence of payment. No direct paid
provisioning method is exposed to HTTP callers.
"""
from __future__ import annotations

from uuid import uuid4

from app.modules.commerce.application.campus_ports import CampusCheckoutUnitOfWork
from app.modules.commerce.domain.campus_order import (
    CampusPaidOrder, UNSETTLED_PAYMENT_STATES, UNSUCCESSFUL_PAYMENT_STATES,
    ensure_campus_payment, ensure_paid_amount_matches,
)
from app.modules.commerce.domain.payment_policy import CHECKOUT_LIFETIME, ensure_supported_provider
from app.modules.commerce.domain.commercial import CampusLicense, LicenseState, license_is_frozen
from app.modules.commerce.domain.model import Money, PaymentIntent, PaymentState, is_reversal, is_success


class CampusPaidCheckoutService:
    def __init__(self, unit_of_work: CampusCheckoutUnitOfWork, commercial, providers, now):
        self.unit_of_work, self.commercial, self.providers, self.now = unit_of_work, commercial, providers, now

    def checkout(self, *, institution_id, actor_id, offer_code, phone_number, provider_name, idempotency_key):
        self.commercial.admin(institution_id, actor_id)
        CampusPaidOrder.ensure_checkout_request(idempotency_key, phone_number)
        provider = self.providers.get(provider_name)
        ensure_supported_provider(provider)
        with self.unit_of_work() as tx:
            existing = tx.find_order_by_key(institution_id, idempotency_key)
            if existing:
                payment = tx.get_payment(existing.payment_id)
                existing.ensure_same_request(account_id=actor_id, offer_code=offer_code, payment=payment,
                                             provider_name=provider_name, phone_number=phone_number)
                return self._response(existing, payment)
            offer = tx.get_offer(offer_code)
            if not offer or not offer.purchasable:
                raise ValueError("paid_campus_offer_unavailable")
            now = self.now()
            payment = PaymentIntent(
                str(uuid4()), actor_id, "campus:" + offer.code, Money(offer.price_cdf), phone_number.strip(),
                "campus:" + institution_id + ":" + idempotency_key, PaymentState.CREATED, provider_name, None,
                now, now, now + CHECKOUT_LIFETIME)
            started = provider.create_payment(payment)
            payment.mark_pending(started.provider_reference, now)
            tx.add_payment(payment)
            order = CampusPaidOrder(
                id=str(uuid4()), institution_id=institution_id, account_id=actor_id, offer_code=offer.code,
                offer_revision=offer.revision, amount_cdf=offer.price_cdf, seats=offer.seats,
                duration_days=offer.duration_days, grace_days=offer.grace_days,
                idempotency_key=idempotency_key, payment_id=payment.id, license_id=None,
                status="pending", created_at=now)
            tx.add_order(order)
            return self._response(order, payment, started)

    @staticmethod
    def _response(order, payment, started=None):
        return {
            "order_id": order.id, "institution_id": order.institution_id, "offer_code": order.offer_code,
            "amount_cdf": order.amount_cdf, "payment_id": order.payment_id, "state": order.status,
            "provider_reference": payment.provider_reference,
            "action_type": started.action_type if started else "prompt",
            "action_value": started.action_value if started else None,
        }

    def is_campus_payment(self, provider_name, provider_reference):
        with self.unit_of_work() as tx:
            payment = tx.find_payment(provider_name, provider_reference)
            return bool(payment and payment.plan_code.startswith("campus:"))

    def verified_event(self, *, provider_name, event):
        """Call only after verifying the provider's webhook signature."""
        event.ensure_from(provider_name)
        with self.unit_of_work() as tx:
            payment = tx.find_payment(provider_name, event.provider_reference, lock=True)
            ensure_campus_payment(payment)
            order = tx.lock_order_by_payment(payment.id)
            ensure_paid_amount_matches(order, payment, event.amount)
            if order.is_paid and is_reversal(event.state):
                # A signed reversal is not a duplicate success. Freeze only
                # the affected grant and preserve payment history for review.
                tx.freeze_reversed_license(order.institution_id, order.license_id)
                order.status = "paid_review"
                payment.state = PaymentState.REVERSED
                payment.updated_at = self.now()
                tx.save_order(order)
                tx.save_payment_state(payment)
                return {"accepted": True, "payment_id": payment.id,
                        "state": order.status, "license_id": order.license_id,
                        "duplicate": False}
            if order.is_paid:
                return {"accepted": True, "payment_id": payment.id, "state": "succeeded",
                        "license_id": order.license_id, "duplicate": True}
            if not order.is_pending or payment.state not in UNSETTLED_PAYMENT_STATES:
                return {"accepted": True, "payment_id": payment.id, "state": order.status,
                        "license_id": order.license_id, "duplicate": True}
            now = self.now()
            if is_success(event.state):
                self._grant(tx, order, payment, now)
            elif event.state in UNSUCCESSFUL_PAYMENT_STATES:
                order.status = event.state.value
                payment.state = event.state
            elif is_reversal(event.state):
                order.status = "paid_review"
                payment.state = PaymentState.REVERSED
            payment.updated_at = now
            tx.save_order(order)
            tx.save_payment_state(payment)
            return {"accepted": True, "payment_id": payment.id, "state": order.status,
                    "license_id": order.license_id, "duplicate": False}

    @staticmethod
    def _grant(tx, order, payment, now):
        previous = tx.lock_latest_license(order.institution_id)
        payment.state = PaymentState.SUCCEEDED
        if previous and license_is_frozen(previous):
            # Preserve confirmed funds for manual resolution, never silently reinstate.
            order.status = "paid_review"
            return
        start, end, grace_until = order.license_period(
            now=now, previous_ends_at=previous.ends_at if previous else None)
        license_ = CampusLicense(
            str(uuid4()), order.institution_id, order.offer_code, LicenseState.ACTIVE, order.seats,
            order.amount_cdf, start, end, grace_until, order.account_id, now)
        tx.add_license(license_)
        order.license_id = license_.id
        order.status = "succeeded"

    def status(self, *, institution_id, actor_id, order_id):
        self.commercial.admin(institution_id, actor_id)
        with self.unit_of_work() as tx:
            order = tx.get_order(order_id)
            if not order or order.institution_id != institution_id:
                raise ValueError("campus_order_not_found")
            return {"order_id": order.id, "status": order.status, "payment_id": order.payment_id,
                    "license_id": order.license_id, "amount_cdf": order.amount_cdf}
