"""Write side of commerce: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional
import json
from datetime import timedelta
from uuid import uuid4, uuid5, NAMESPACE_URL
from app.modules.commerce.domain.commercial import *
from app.modules.commerce.application.campus_access import CampusAccess


class CommercialCommands:
    def __init__(self, queries, unit_of_work, repo, campus: CampusAccess, now, audit=None):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo; self.campus=campus; self.now=now; self.audit=audit
    @transactional
    def create_license(self,*,institution_id,actor_id,plan_code,seats,price_cdf,duration_days=DEFAULT_LICENSE_DURATION_DAYS,grace_days=DEFAULT_LICENSE_GRACE_DAYS):
        self.queries.admin(institution_id,actor_id)
        CampusLicense.ensure_complimentary(price_cdf)
        CampusLicense.ensure_valid_terms(seats=seats,price_cdf=price_cdf,duration_days=duration_days,grace_days=grace_days,plan_code=plan_code)
        now=self.now()
        lic=CampusLicense(str(uuid4()),institution_id,plan_code,LicenseState.ACTIVE,seats,price_cdf,now,now+timedelta(days=duration_days),now+timedelta(days=duration_days+grace_days),actor_id,now)
        self.repo.save_license(lic)
        # A complimentary administrative grant is not revenue: never invent a 1 FC charge.
        # The license itself and audit record provide the non-financial trace.
        if self.audit:self.audit.write(actor_id=actor_id,action='commerce.campus_license.created',entity_type='campus_license',entity_id=lic.id,metadata={'institution_id':institution_id,'seats':seats})
        return lic
    @transactional
    def renew_license(self, *, institution_id, actor_id, renewal_reference, plan_code, seats, price_cdf, duration_days=DEFAULT_LICENSE_DURATION_DAYS, grace_days=DEFAULT_LICENSE_GRACE_DAYS):
        """Administrative provisioning only; never initiates or confirms a payment."""
        self.queries.admin(institution_id, actor_id)
        CampusLicense.ensure_complimentary_renewal(price_cdf, renewal_reference)
        CampusLicense.ensure_valid_terms(seats=seats, price_cdf=price_cdf, duration_days=duration_days,
                                         grace_days=grace_days, plan_code=plan_code)
        now = self.now()
        license_id = str(uuid5(NAMESPACE_URL, f'edunova:campus-renewal:{institution_id}:{renewal_reference}'))
        lic = self.repo.renew_license_atomic(
            institution_id=institution_id, license_id=license_id, plan_code=plan_code,
            seats=seats, price_cdf=price_cdf, duration_days=duration_days,
            grace_days=grace_days, actor_id=actor_id, now=now,
        )
        return lic
    @transactional
    def suspend_license(self,*,institution_id,actor_id):
        self.queries.admin(institution_id,actor_id); lic=self.repo.current_license(institution_id)
        if not lic:raise ValueError('license_not_found')
        self.repo.update_license_state(lic.id,LicenseState.SUSPENDED);return self.repo.current_license(institution_id)
    @transactional
    def cancel_license(self,*,institution_id,actor_id):
        self.queries.admin(institution_id,actor_id); lic=self.repo.current_license(institution_id)
        if not lic:raise ValueError('license_not_found')
        self.repo.update_license_state(lic.id,LicenseState.CANCELED);return self.repo.current_license(institution_id)
    @transactional
    def create_partner(self,*,actor_id,institution_id,name,share_bps):
        self.queries.platform_finance(actor_id); p=RevenuePartner(str(uuid4()),name,share_bps,PartnerState.ACTIVE,self.now()); self.repo.save_partner(p); return p
    @transactional
    def create_share_rule(self,*,actor_id,institution_id,partner_id,share_bps,product_code=None):
        self.queries.platform_finance(actor_id); r=RevenueShareRule(str(uuid4()),partner_id,institution_id,product_code,share_bps,self.now(),None); self.repo.save_rule(r); return r
    @transactional
    def record_revenue_share(self,*,institution_id,account_id,product_code,reference_id,gross_cdf):
        ensure_positive_gross(gross_cdf)
        rule=self.repo.active_rule(institution_id,product_code,self.now())
        if not rule:return None
        partner=partner_share_amount(gross_cdf,rule.share_bps); platform=gross_cdf-partner; now=self.now()
        # Idempotent business event: duplicate provider callbacks cannot duplicate revenue.
        if self.repo.ledger_has(LedgerKind.PAYMENT,'payment',reference_id,rule.partner_id):return {'gross_cdf':gross_cdf,'partner_cdf':partner,'platform_cdf':platform,'partner_id':rule.partner_id,'duplicate':True}
        self.repo.append_ledger(CommercialLedgerEntry(str(uuid4()),institution_id,account_id,rule.partner_id,LedgerKind.PAYMENT,'payment',reference_id,gross_cdf,now))
        if partner:self.repo.append_ledger(CommercialLedgerEntry(str(uuid4()),institution_id,account_id,rule.partner_id,LedgerKind.PARTNER_SHARE,'payment',reference_id,-partner,now))
        return {'gross_cdf':gross_cdf,'partner_cdf':partner,'platform_cdf':platform,'partner_id':rule.partner_id,'duplicate':False}
    @transactional
    def record_refund(self,*,institution_id,account_id,product_code,reference_id,original_reference_id,gross_cdf):
        ensure_positive_refund(gross_cdf)
        rule=self.repo.active_rule(institution_id,product_code,self.now());now=self.now()
        if not rule:return None
        partner=partner_share_amount(gross_cdf,rule.share_bps)
        if self.repo.ledger_has(LedgerKind.REFUND,'refund',reference_id,rule.partner_id):return {'duplicate':True}
        meta=json.dumps({'original_reference_id':original_reference_id},sort_keys=True)
        self.repo.append_ledger(CommercialLedgerEntry(str(uuid4()),institution_id,account_id,rule.partner_id,LedgerKind.REFUND,'refund',reference_id,-gross_cdf,now,meta))
        if partner:self.repo.append_ledger(CommercialLedgerEntry(str(uuid4()),institution_id,account_id,rule.partner_id,LedgerKind.ADJUSTMENT,'refund',reference_id,partner,now,meta))
        return {'gross_cdf':-gross_cdf,'partner_cdf':-partner,'platform_cdf':-(gross_cdf-partner),'partner_id':rule.partner_id,'duplicate':False}
    @transactional
    def settle_partner(self,*,actor_id,institution_id,partner_id,period_start,period_end):
        self.queries.platform_finance(actor_id)
        PartnerSettlement.ensure_period(period_start,period_end)
        rows=self.repo.partner_entries(partner_id,period_start,period_end)
        gross=sum(x.amount_cdf for x in rows if x.kind in {LedgerKind.PAYMENT,LedgerKind.REFUND})
        partner=-sum(x.amount_cdf for x in rows if x.kind==LedgerKind.PARTNER_SHARE)-sum(x.amount_cdf for x in rows if x.kind==LedgerKind.ADJUSTMENT)
        platform=gross-partner
        s=PartnerSettlement(str(uuid4()),partner_id,period_start,period_end,gross,partner,platform,SettlementState.CALCULATED.value,self.now()); return self.repo.save_settlement(s)
    @transactional
    def close_settlement(self,*,actor_id,institution_id,settlement_id):
        self.queries.platform_finance(actor_id);return self.repo.transition_settlement(settlement_id,CLOSABLE_SETTLEMENT_STATES,SettlementState.CLOSED.value)
    @transactional
    def mark_settlement_paid(self,*,actor_id,institution_id,settlement_id):
        self.queries.platform_finance(actor_id);s=self.repo.transition_settlement(settlement_id,PAYABLE_SETTLEMENT_STATES,SettlementState.PAID.value)
        payout=PartnerSettlement.payout_amount(s.partner_cdf)
        if payout:self.repo.append_ledger(CommercialLedgerEntry(str(uuid4()),institution_id,None,s.partner_id,LedgerKind.SETTLEMENT,'partner_settlement',s.id,-payout,self.now()))
        return s
