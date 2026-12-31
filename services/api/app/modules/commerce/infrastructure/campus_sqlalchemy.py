"""SQLAlchemy adapters for campus offers and paid checkout."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, fields
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, UniqueConstraint, select
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.commerce.domain.campus_offer import CampusOffer
from app.modules.commerce.domain.campus_order import CampusPaidOrder
from app.modules.commerce.domain.commercial import CampusLicense, LicenseState
from app.modules.commerce.infrastructure.sqlalchemy_repo import (
    CampusLicenseRow, PaymentIntentRow, _payment, _utc, lock_institution_licensing,
)
from app.shared.infrastructure.database import Base


class CampusOfferRow(Base):
    __tablename__ = "campus_commercial_offers"
    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    label: Mapped[str] = mapped_column(String(160))
    price_cdf: Mapped[int] = mapped_column(Integer)
    seats: Mapped[int] = mapped_column(Integer)
    duration_days: Mapped[int] = mapped_column(Integer)
    grace_days: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=False)
    revision: Mapped[int] = mapped_column(Integer)
    updated_by: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CampusPaidOrderRow(Base):
    __tablename__ = "campus_paid_orders"
    __table_args__ = (UniqueConstraint("institution_id", "idempotency_key", name="uq_campus_paid_order_idempotency"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    institution_id: Mapped[str] = mapped_column(String(64), index=True)
    account_id: Mapped[str] = mapped_column(String(64))
    offer_code: Mapped[str] = mapped_column(String(64))
    offer_revision: Mapped[int] = mapped_column(Integer)
    amount_cdf: Mapped[int] = mapped_column(Integer)
    seats: Mapped[int] = mapped_column(Integer)
    duration_days: Mapped[int] = mapped_column(Integer)
    grace_days: Mapped[int] = mapped_column(Integer)
    idempotency_key: Mapped[str] = mapped_column(String(128))
    payment_id: Mapped[str] = mapped_column(String(64), unique=True)
    license_id: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    status: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True))


def _offer(row: CampusOfferRow) -> CampusOffer:
    return CampusOffer(**{f.name: getattr(row, f.name) for f in fields(CampusOffer)})


def _order(row: CampusPaidOrderRow | None) -> CampusPaidOrder | None:
    if row is None:
        return None
    return CampusPaidOrder(**{f.name: getattr(row, f.name) for f in fields(CampusPaidOrder)})


class SqlAlchemyCampusOfferRepository:
    def __init__(self, sessions):
        self.sessions = sessions

    def list_all(self):
        with self.sessions() as s:
            return [_offer(x) for x in s.scalars(select(CampusOfferRow).order_by(CampusOfferRow.code))]

    def list_purchasable(self):
        query = (select(CampusOfferRow)
                 .where(CampusOfferRow.active.is_(True), CampusOfferRow.price_cdf > 0)
                 .order_by(CampusOfferRow.price_cdf))
        with self.sessions() as s:
            return [_offer(x) for x in s.scalars(query)]

    def save_if_revision(self, offer, *, expected_revision, actor_id, now):
        with self.sessions.begin() as s:
            row = s.scalar(select(CampusOfferRow).where(CampusOfferRow.code == offer.code).with_for_update())
            if (row.revision if row else 0) != expected_revision:
                return False
            if row is None:
                row = CampusOfferRow(code=offer.code)
                s.add(row)
            for name, value in asdict(offer).items():
                setattr(row, name, value)
            row.label = offer.label.strip()
            row.updated_by = actor_id
            row.updated_at = now
        return True


class _CampusCheckoutTransaction:
    def __init__(self, session):
        self.s = session

    def get_offer(self, code):
        row = self.s.get(CampusOfferRow, code)
        return _offer(row) if row else None

    def find_order_by_key(self, institution_id, key):
        return _order(self.s.scalar(select(CampusPaidOrderRow).where(
            CampusPaidOrderRow.institution_id == institution_id, CampusPaidOrderRow.idempotency_key == key)))

    def get_order(self, order_id):
        return _order(self.s.get(CampusPaidOrderRow, order_id))

    def lock_order_by_payment(self, payment_id):
        return _order(self.s.scalar(select(CampusPaidOrderRow)
                                    .where(CampusPaidOrderRow.payment_id == payment_id).with_for_update()))

    def add_order(self, order):
        self.s.add(CampusPaidOrderRow(**asdict(order)))

    def save_order(self, order):
        row = self.s.get(CampusPaidOrderRow, order.id)
        row.status, row.license_id = order.status, order.license_id

    def get_payment(self, payment_id):
        row = self.s.get(PaymentIntentRow, payment_id)
        return _payment(row) if row else None

    def find_payment(self, provider, reference, *, lock=False):
        query = select(PaymentIntentRow).where(
            PaymentIntentRow.provider == provider, PaymentIntentRow.provider_reference == reference)
        row = self.s.scalar(query.with_for_update() if lock else query)
        return _payment(row) if row else None

    def add_payment(self, p):
        self.s.add(PaymentIntentRow(
            id=p.id, account_id=p.account_id, plan_code=p.plan_code, amount_cdf=p.amount.amount,
            phone_number=p.phone_number, idempotency_key=p.idempotency_key, state=p.state.value,
            provider=p.provider, provider_reference=p.provider_reference, created_at=p.created_at,
            updated_at=p.updated_at, expires_at=p.expires_at, metadata_json="{}"))

    def save_payment_state(self, p):
        row = self.s.get(PaymentIntentRow, p.id)
        row.state, row.updated_at = p.state.value, p.updated_at

    def lock_latest_license(self, institution_id):
        lock_institution_licensing(self.s, institution_id)
        r = self.s.scalar(select(CampusLicenseRow).where(CampusLicenseRow.institution_id == institution_id)
                          .order_by(CampusLicenseRow.ends_at.desc()).limit(1).with_for_update())
        if r is None:
            return None
        return CampusLicense(r.id, r.institution_id, r.plan_code, LicenseState(r.state), r.seats, r.price_cdf,
                             _utc(r.starts_at), _utc(r.ends_at), _utc(r.grace_until), r.created_by,
                             _utc(r.created_at))

    def freeze_reversed_license(self, institution_id, license_id):
        lock_institution_licensing(self.s, institution_id)
        row = self.s.scalar(select(CampusLicenseRow).where(
            CampusLicenseRow.id == license_id,
            CampusLicenseRow.institution_id == institution_id).with_for_update())
        if row is None:
            raise ValueError("campus_paid_license_not_found")
        if row.state != LicenseState.CANCELED.value:
            row.state = LicenseState.SUSPENDED.value

    def add_license(self, x):
        values = asdict(x)
        values["state"] = x.state.value
        self.s.add(CampusLicenseRow(**values))


class SqlAlchemyCampusCheckoutUnitOfWork:
    def __init__(self, sessions):
        self.sessions = sessions

    @contextmanager
    def __call__(self):
        with self.sessions.begin() as session:
            yield _CampusCheckoutTransaction(session)
