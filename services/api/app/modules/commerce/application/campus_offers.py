"""Use cases of the versioned institutional offer catalogue."""
from __future__ import annotations

from app.modules.commerce.application.campus_ports import CampusOfferRepository
from app.modules.commerce.domain.campus_offer import CampusOffer

__all__ = ["CampusOffer", "CampusOfferService"]


class CampusOfferService:
    def __init__(self, offers: CampusOfferRepository, governance, now):
        self.offers = offers
        self.governance = governance
        self.now = now

    def _require(self, actor_id):
        self.governance.require(actor_id, "platform.roles.manage")

    def list(self, *, actor_id):
        self._require(actor_id)
        return self.offers.list_all()

    def list_public(self):
        """Only active paid offers; never expose governance-only drafts."""
        return self.offers.list_purchasable()

    def put(self, *, actor_id, offer: CampusOffer, expected_revision: int):
        self._require(actor_id)
        if expected_revision < 0:
            raise ValueError("invalid_expected_revision")
        if offer.revision != expected_revision + 1 or not self.offers.save_if_revision(
            offer, expected_revision=expected_revision, actor_id=actor_id, now=self.now()
        ):
            raise ValueError("campus_offer_revision_conflict")
        return offer
