from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

class LicenseState(StrEnum): ACTIVE='active'; GRACE='grace'; SUSPENDED='suspended'; EXPIRED='expired'; CANCELED='canceled'
class LedgerKind(StrEnum): PAYMENT='payment'; REFUND='refund'; LICENSE='license'; PARTNER_SHARE='partner_share'; SETTLEMENT='settlement'; ADJUSTMENT='adjustment'
class PartnerState(StrEnum): ACTIVE='active'; SUSPENDED='suspended'
class SettlementState(StrEnum): CALCULATED='calculated'; CLOSED='closed'; PAID='paid'; VOID='void'

COMMERCE_ADMIN_ROLES = frozenset({'owner', 'rector', 'admin'})
DEFAULT_LICENSE_DURATION_DAYS = 365
DEFAULT_LICENSE_GRACE_DAYS = 14
# Revenue shares are expressed in basis points: 10000 is the whole amount.
FULL_SHARE_BPS = 10000
# A settlement is closed once calculated, and paid once closed.
CLOSABLE_SETTLEMENT_STATES = frozenset({SettlementState.CALCULATED.value})
PAYABLE_SETTLEMENT_STATES = frozenset({SettlementState.CLOSED.value})

def may_administer_campus_commerce(role) -> bool:
    return role in COMMERCE_ADMIN_ROLES

def partner_share_amount(gross_cdf, share_bps):
    """Rounded down: the remainder stays with the platform."""
    return (gross_cdf * share_bps) // FULL_SHARE_BPS

def license_is_frozen(license_) -> bool:
    """Suspended or canceled rights are never reinstated by a payment or a renewal."""
    return license_.state in {LicenseState.SUSPENDED, LicenseState.CANCELED}

def renewal_period(*, now:datetime, previous_ends_at:datetime|None, duration_days:int, grace_days:int):
    """(start, end, grace_until). The paid period is extended, never the grace window."""
    start = max(now, previous_ends_at) if previous_ends_at is not None else now
    end = start + timedelta(days=duration_days)
    return start, end, end + timedelta(days=grace_days)

@dataclass(frozen=True, slots=True)
class CampusLicense:
    id:str; institution_id:str; plan_code:str; state:LicenseState; seats:int; price_cdf:int; starts_at:datetime; ends_at:datetime; grace_until:datetime|None; created_by:str; created_at:datetime
    def __post_init__(self):
        if (self.seats < 1 or self.price_cdf < 0 or self.ends_at <= self.starts_at
            or (self.grace_until is not None and self.grace_until < self.ends_at)):
            raise ValueError('invalid_campus_license')
    @staticmethod
    def ensure_complimentary(price_cdf) -> None:
        """Without a verified payment only a free licence can be provisioned."""
        if price_cdf != 0: raise ValueError('verified_payment_required_for_paid_campus_license')
    @staticmethod
    def ensure_complimentary_renewal(price_cdf, renewal_reference) -> None:
        if price_cdf != 0: raise ValueError('verified_payment_required_for_paid_campus_renewal')
        if (not isinstance(renewal_reference, str) or not 1 <= len(renewal_reference) <= 128
            or renewal_reference != renewal_reference.strip()
            or any(ord(char) < 32 or ord(char) == 127 for char in renewal_reference)):
            raise ValueError('invalid_renewal_reference')
    @staticmethod
    def ensure_valid_terms(*, seats, price_cdf, duration_days, grace_days, plan_code) -> None:
        if not isinstance(seats, int) or isinstance(seats, bool) or not 1 <= seats <= 100000:
            raise ValueError('invalid_license_seats')
        if not isinstance(price_cdf, int) or isinstance(price_cdf, bool) or price_cdf < 0:
            raise ValueError('invalid_license_price')
        if not 1 <= duration_days <= 3660 or not 0 <= grace_days <= 90:
            raise ValueError('invalid_license_duration')
        if (not isinstance(plan_code, str) or not plan_code.strip()
            or plan_code != plan_code.strip() or len(plan_code) > 128
            or any(ord(c) < 32 or ord(c) == 127 for c in plan_code)):
            raise ValueError('invalid_plan_code')
    @staticmethod
    def ensure_renewable_terms(seats, price_cdf) -> None:
        if seats < 1 or price_cdf < 0: raise ValueError('invalid_campus_license')
    @staticmethod
    def ensure_same_renewal(existing, *, institution_id, plan_code, seats, price_cdf, duration_days, grace_days) -> None:
        """A renewal reference never stands for different terms."""
        if (existing.institution_id != institution_id or existing.plan_code != plan_code
            or existing.seats != seats or existing.price_cdf != price_cdf
            or existing.ends_at - existing.starts_at != timedelta(days=duration_days)
            or existing.grace_until - existing.ends_at != timedelta(days=grace_days)):
            raise ValueError('renewal_reference_conflict')
    @staticmethod
    def ensure_extendable(previous) -> None:
        """Suspended or canceled rights are never extended without a separate governance decision."""
        if previous and license_is_frozen(previous):
            raise ValueError('license_suspended_or_canceled')
    def effective_state(self, now:datetime) -> LicenseState:
        if license_is_frozen(self): return self.state
        if now < self.starts_at:return LicenseState.EXPIRED
        if now < self.ends_at:return LicenseState.ACTIVE
        if self.grace_until and now < self.grace_until:return LicenseState.GRACE
        return LicenseState.EXPIRED
    def permits(self, now:datetime, active_students:int) -> bool:
        return self.effective_state(now) in {LicenseState.ACTIVE,LicenseState.GRACE} and active_students <= self.seats

@dataclass(frozen=True, slots=True)
class CommercialLedgerEntry:
    id:str; institution_id:str|None; account_id:str|None; partner_id:str|None; kind:LedgerKind; reference_type:str; reference_id:str; amount_cdf:int; created_at:datetime; metadata_json:str='{}'
    def __post_init__(self):
        if self.amount_cdf == 0: raise ValueError('zero_ledger_entry')

@dataclass(frozen=True, slots=True)
class RevenuePartner:
    id:str; name:str; share_bps:int; state:PartnerState; created_at:datetime
    def __post_init__(self):
        if not 0 <= self.share_bps <= FULL_SHARE_BPS: raise ValueError('invalid_partner_share')

@dataclass(frozen=True, slots=True)
class RevenueShareRule:
    id:str; partner_id:str; institution_id:str|None; product_code:str|None; share_bps:int; starts_at:datetime; ends_at:datetime|None
    def __post_init__(self):
        if not 0 <= self.share_bps <= FULL_SHARE_BPS: raise ValueError('invalid_revenue_share')

@dataclass(frozen=True, slots=True)
class PartnerSettlement:
    id:str; partner_id:str; period_start:datetime; period_end:datetime; gross_cdf:int; partner_cdf:int; platform_cdf:int; status:str; created_at:datetime
    def __post_init__(self):
        self.ensure_period(self.period_start, self.period_end)
    @staticmethod
    def transition_needed(current_status, from_states, to_state) -> bool:
        """False when already there; any other origin than the allowed ones is refused."""
        if current_status == to_state: return False
        if current_status not in from_states: raise ValueError('invalid_settlement_transition')
        return True
    @staticmethod
    def payout_amount(partner_cdf) -> int:
        """What is actually paid out; nothing when the partner is owed nothing or owes money."""
        return max(partner_cdf, 0)
    @staticmethod
    def ensure_period(period_start, period_end) -> None:
        if period_end <= period_start: raise ValueError('invalid_settlement_period')

def ensure_positive_gross(gross_cdf) -> None:
    if gross_cdf <= 0: raise ValueError('invalid_gross_amount')

def ensure_positive_refund(gross_cdf) -> None:
    if gross_cdf <= 0: raise ValueError('invalid_refund_amount')

@dataclass(frozen=True, slots=True)
class ReconciliationResult:
    provider:str; expected_count:int; matched_count:int; missing_provider_refs:tuple[str,...]; amount_mismatch_refs:tuple[str,...]; unknown_provider_refs:tuple[str,...]
    @property
    def clean(self)->bool:return not (self.missing_provider_refs or self.amount_mismatch_refs or self.unknown_provider_refs)


# Partners are paid by the platform, so their terms and settlements are decided
# there: an institution is a customer and never sets who earns what.
PARTNER_MONEY_PERMISSIONS = frozenset({'platform.commerce.manage', 'platform.roles.manage'})


def ensure_may_manage_partner_money(permissions) -> None:
    if not PARTNER_MONEY_PERMISSIONS & set(permissions):
        raise PermissionError('platform_finance_required')
