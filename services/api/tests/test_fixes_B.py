"""Block B (money): regressions for reported defects."""
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import create_engine, event as sa_event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from split_services import commerce_service, commercial_service
from app.modules.assistant.infrastructure.provider_config import load_external_ai_providers
from app.modules.commerce.domain.commercial import (
    CommercialLedgerEntry, LedgerKind, PartnerSettlement, SettlementState,
)
from app.modules.commerce.domain.model import (
    AiWallet, Money, PaymentState, Plan, Receipt, WebhookEvent,
)
from app.modules.commerce.infrastructure import memory, sqlalchemy_repo as sql
from app.modules.commerce.infrastructure.campus_sqlalchemy import SqlAlchemyCampusCheckoutUnitOfWork
from app.modules.student_finance.domain.model import ChargeState, StudentCharge
from app.modules.student_finance.domain.policies import schedule_installments
from app.shared.infrastructure.database import Base

NOW = datetime(2026, 9, 20, 12, 0, tzinfo=UTC)


def session_factory():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)


def locked_tables(factory, action):
    """Tables read with FOR UPDATE while `action` runs (SQLite ignores the clause itself)."""
    locked = []

    def watch(state):
        if state.is_select and state.statement._for_update_arg is not None:
            locked.extend(f.name for f in state.statement.get_final_froms())

    sa_event.listen(factory.class_, "do_orm_execute", watch)
    try:
        action()
    finally:
        sa_event.remove(factory.class_, "do_orm_execute", watch)
    return locked


class Clock:
    value = NOW
    def __call__(self):
        return self.value


def make_service(kind="memory"):
    clock = Clock()
    if kind == "memory":
        payments, entitlements = memory.InMemoryPaymentRepository(), memory.InMemoryEntitlementRepository()
        wallets, receipts = memory.InMemoryAiWalletRepository(), memory.InMemoryReceiptRepository()
        inbox = memory.InMemoryWebhookInbox()
        settlement = memory.InMemoryCommerceSettlement(
            payments=payments, entitlements=entitlements, wallets=wallets, receipts=receipts, inbox=inbox)
    else:
        sf = session_factory()
        payments, entitlements = sql.SqlAlchemyPaymentRepository(sf), sql.SqlAlchemyEntitlementRepository(sf)
        wallets, receipts = sql.SqlAlchemyAiWalletRepository(sf), sql.SqlAlchemyReceiptRepository(sf)
        inbox, settlement = sql.SqlAlchemyWebhookInbox(sf), sql.SqlAlchemyCommerceSettlement(sf)
    catalog = memory.StaticPlanCatalog([Plan(code="premium-30d", name="Premium", price=Money(3000))])
    provider = memory.FakeMobileMoneyProvider()
    service = commerce_service(payments=payments, entitlements=entitlements, wallets=wallets, receipts=receipts,
                               inbox=inbox, catalog=catalog, providers={provider.name: provider},
                               settlement=settlement, now=clock)
    return service, clock, settlement, payments, wallets


def checkout(service, key="idem-key-001", phone="+243999000111"):
    return service.create_checkout(account_id="a1", plan_code="premium-30d", phone_number=phone,
                                   idempotency_key=key, provider_name="sandbox-mobile-money").payment


def send(service, payment, state, event_id):
    return service.process_webhook(provider_name=payment.provider, event=WebhookEvent(
        provider=payment.provider, event_id=event_id, provider_reference=payment.provider_reference,
        state=state, amount=payment.amount, received_at=NOW))


@pytest.mark.parametrize("adapter", ["memory", "sql"])
@pytest.mark.parametrize("late", [PaymentState.FAILED, PaymentState.CANCELED, PaymentState.EXPIRED])
@pytest.mark.parametrize("settled", [PaymentState.SUCCEEDED, PaymentState.REVERSED])
def test_late_terminal_event_never_downgrades_a_settled_payment(adapter, late, settled):
    service, _, _, payments, _ = make_service(adapter)
    payment = checkout(service)
    send(service, payment, PaymentState.SUCCEEDED, "ok")
    if settled == PaymentState.REVERSED:
        send(service, payment, PaymentState.REVERSED, "back")
    returned = send(service, payment, late, "late")
    assert returned.state == settled
    assert payments.get(payment.id).state == settled


@pytest.mark.parametrize("adapter", ["memory", "sql"])
def test_reversed_payment_cannot_succeed_again(adapter):
    service, *_ = make_service(adapter)
    payment = checkout(service)
    send(service, payment, PaymentState.SUCCEEDED, "ok")
    send(service, payment, PaymentState.REVERSED, "back")
    with pytest.raises(ValueError, match="reversed_payment_cannot_succeed"):
        send(service, payment, PaymentState.SUCCEEDED, "again")


@pytest.mark.parametrize("adapter", ["memory", "sql"])
def test_checkout_stores_the_stripped_phone_and_replays(adapter):
    service, *_ = make_service(adapter)
    first = checkout(service, phone="  +243999000111 ")
    assert first.phone_number == "+243999000111"
    assert checkout(service, phone="  +243999000111 ").id == first.id


@pytest.mark.parametrize("credits", [0, -1])
def test_memory_reservation_refuses_non_positive_credits_like_sql(credits):
    service, _, _, _, wallets = make_service()
    wallets.save(AiWallet(account_id="a1", included_balance=3))
    with pytest.raises(ValueError, match="credits must be > 0"):
        service.reserve_ai_credits(account_id="a1", credits=credits)
    assert wallets.get("a1").balance == 3


def test_memory_reads_do_not_write_and_do_not_alias():
    wallets = memory.InMemoryAiWalletRepository()
    entitlements = memory.InMemoryEntitlementRepository()
    wallets.get("nobody")
    entitlements.get("nobody")
    assert wallets.items == {} and entitlements.items == {}
    wallets.save(AiWallet(account_id="a1", included_balance=3))
    wallets.get("a1").included_balance = 99
    assert wallets.get("a1").balance == 3


def test_memory_receipts_are_newest_first_like_sql():
    repo = memory.InMemoryReceiptRepository()
    for n in (1, 2):
        repo.save(Receipt(id=f"r{n}", payment_id=f"p{n}", account_id="a1", amount=Money(1),
                          issued_at=NOW + timedelta(days=n), description="x"))
    assert [r.id for r in repo.list_for_account("a1")] == ["r2", "r1"]


# --- AI reservation expiry ---

def funded(adapter):
    service, clock, _, _, wallets = make_service(adapter)
    wallets.save(AiWallet(account_id="a1", included_balance=2))
    return service, clock, wallets


@pytest.mark.parametrize("adapter", ["memory", "sql"])
def test_expired_hold_cannot_be_committed_and_is_given_back(adapter):
    service, clock, wallets = funded(adapter)
    held = service.reserve_ai_credits(account_id="a1", credits=2)
    clock.value = held.expires_at
    with pytest.raises(ValueError, match="invalid_ai_reservation"):
        service.commit_ai_reservation(held.id)
    assert service.release_ai_reservation(held.id) == 2
    assert wallets.get("a1").lifetime_spent == 0


@pytest.mark.parametrize("adapter", ["memory", "sql"])
@pytest.mark.parametrize("spend", ["reserve_ai_credits", "consume_ai_credits"])
def test_abandoned_hold_is_reclaimed_before_the_next_spend(adapter, spend):
    service, clock, wallets = funded(adapter)
    held = service.reserve_ai_credits(account_id="a1", credits=2)
    clock.value = held.expires_at
    getattr(service, spend)(account_id="a1", credits=2)
    assert wallets.get("a1").balance == 0
    with pytest.raises(ValueError, match="invalid_ai_reservation"):
        service.commit_ai_reservation(held.id)
    # Releasing an expired hold again never credits twice.
    assert service.release_ai_reservation(held.id) == 0


@pytest.mark.parametrize("adapter", ["memory", "sql"])
def test_running_hold_is_not_reclaimed(adapter):
    service, clock, _ = funded(adapter)
    held = service.reserve_ai_credits(account_id="a1", credits=2)
    clock.value = held.expires_at - timedelta(seconds=1)
    with pytest.raises(ValueError, match="insufficient_ai_credits"):
        service.reserve_ai_credits(account_id="a1", credits=1)
    assert service.commit_ai_reservation(held.id) == 0


# --- locks ---

@pytest.mark.parametrize("state", [PaymentState.SUCCEEDED, PaymentState.REVERSED])
def test_settlement_locks_the_wallet(state):
    sf = session_factory()
    repo, settlement = sql.SqlAlchemyPaymentRepository(sf), sql.SqlAlchemyCommerceSettlement(sf)
    service, *_ = make_service()
    payment = checkout(service)
    repo.save(payment)
    plan = Plan(code="premium-30d", name="Premium", price=Money(3000))
    receipt = Receipt(id="r1", payment_id=payment.id, account_id="a1", amount=payment.amount,
                      issued_at=NOW, description="x")
    hook = WebhookEvent("p", "e1", "ref", state, payment.amount, NOW)
    success = lambda: settlement.apply_success(payment=payment, plan=plan, receipt=receipt, event=hook, now=NOW)
    if state == PaymentState.SUCCEEDED:
        assert "ai_wallets" in locked_tables(sf, success)
    else:
        success()
        assert "ai_wallets" in locked_tables(
            sf, lambda: settlement.apply_reversal(payment=payment, event=hook, now=NOW))


def test_campus_renewal_locks_the_institution_licences():
    sf = session_factory()
    repo = sql.SqlAlchemyCommercialRepository(sf)
    renew = lambda: repo.renew_license_atomic(
        institution_id="u", license_id="l1", plan_code="x", seats=1, price_cdf=0,
        duration_days=30, grace_days=0, actor_id="a", now=NOW)
    assert "campus_licenses" in locked_tables(sf, renew)


def test_settlement_transition_locks_the_settlement():
    sf = session_factory()
    repo = sql.SqlAlchemyCommercialRepository(sf)
    repo.save_settlement(PartnerSettlement("s1", "p", NOW, NOW + timedelta(days=1), 0, 0, 0,
                                           SettlementState.CALCULATED.value, NOW))
    assert "partner_settlements" in locked_tables(
        sf, lambda: repo.transition_settlement("s1", {"calculated"}, "closed"))


def test_first_licence_is_serialized_by_an_advisory_lock_on_postgresql():
    calls = []

    class Session:
        class bind:
            class dialect:
                name = "postgresql"
        def get_bind(self):
            return self.bind
        def execute(self, statement, params):
            calls.append((str(statement), params))
        def scalars(self, statement):
            class Rows:
                def all(self):
                    return []
            return Rows()

    sql.lock_institution_licensing(Session(), "u")
    assert "pg_advisory_xact_lock" in calls[0][0] and calls[0][1] == {"scope": "campus-license:u"}


def test_paid_campus_grant_takes_the_same_licensing_lock(monkeypatch):
    seen = []
    from app.modules.commerce.infrastructure import campus_sqlalchemy
    monkeypatch.setattr(campus_sqlalchemy, "lock_institution_licensing", lambda s, i: seen.append(i))
    with SqlAlchemyCampusCheckoutUnitOfWork(session_factory())() as tx:
        assert tx.lock_latest_license("u") is None
    assert seen == ["u"]


# --- partner payout ---

class Platform:
    permissions = frozenset({"platform.commerce.manage"})
    active = True
    def membership(self, account_id):
        return self


@pytest.mark.parametrize("partner_cdf,expected", [(0, []), (-500, []), (750, [-750])])
def test_marking_a_settlement_paid_books_only_what_is_owed(partner_cdf, expected):
    repo = sql.SqlAlchemyCommercialRepository(session_factory())
    service = commercial_service(repo, None, lambda: NOW, platform=Platform())
    repo.save_settlement(PartnerSettlement("s1", "p", NOW - timedelta(days=1), NOW + timedelta(days=1),
                                           1000, partner_cdf, 1000 - partner_cdf,
                                           SettlementState.CLOSED.value, NOW))
    paid = service.mark_settlement_paid(actor_id="a", institution_id="u", settlement_id="s1")
    assert paid.status == "paid"
    booked = [e.amount_cdf for e in repo.partner_entries("p", NOW - timedelta(days=1), NOW + timedelta(days=1))
              if e.kind == LedgerKind.SETTLEMENT]
    assert booked == expected


# --- student finance ---

def test_payment_plan_total_ignores_void_charges():
    def charge(id, amount, state):
        return StudentCharge(id, "i", "s", "reg", id, id, id, amount, 0, "CDF", None, state, NOW)

    lines = schedule_installments(
        [(1, 100, date(2026, 10, 1))],
        [charge("a", 100, ChargeState.OPEN), charge("b", 40, ChargeState.VOID)],
        iter(["l1"]).__next__)
    assert [x.amount_minor for x in lines] == [100]


# --- assistant ---

@pytest.mark.parametrize("name,value", [
    ("AI_FLASH_CREDITS", "0"), ("AI_FLASH_CREDITS", "-5"), ("AI_FLASH_CONTEXT", "100"),
    ("AI_REASONING_CREDITS", "0"), ("AI_REASONING_CONTEXT", "0"),
])
def test_single_provider_environment_validates_model_limits(name, value):
    env = {"AI_PROVIDER_BASE_URL": "https://api.example/v1", "AI_PROVIDER_API_KEY": "k",
           "AI_FLASH_MODEL": "flash", "AI_REASONING_MODEL": "reason", name: value}
    with pytest.raises(RuntimeError, match="invalid_ai_model_limits"):
        load_external_ai_providers(env)
