"""Write side of trust_governance: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional
from datetime import datetime
from uuid import uuid4
import hashlib, json
from app.modules.trust_governance.application.ports import MfaVault
from app.modules.trust_governance.domain.model import *

PERSONAL_ONLY={'tutor_conversation','private_document','personal_study_activity','personal_note'}


class TrustGovernanceCommands:
    def __init__(self, queries, unit_of_work, repo, now, mfa_vault:MfaVault|None=None):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo; self.now=now; self.mfa_vault=mfa_vault
    @transactional
    def record_consent(self, *, account_id:str,purpose:str,policy_version:str,granted:bool,source='user'):
        item=ConsentRecord.record(str(uuid4()),account_id,purpose,policy_version,granted,self.now(),source)
        self.repo.save_consent(item); self._ledger(account_id,'privacy.consent.recorded','consent',item.id,{'purpose':item.purpose,'state':item.state.value,'policy_version':item.policy_version}); return item
    @transactional
    def request_privacy_action(self, *, account_id:str,kind:PrivacyRequestKind):
        item=PrivacyRequest(str(uuid4()),account_id,kind,PrivacyRequestState.REQUESTED,self.now()); self.repo.save_privacy_request(item); self._ledger(account_id,'privacy.request.created','privacy_request',item.id,{'kind':kind.value}); return item
    @transactional
    def begin_mfa_enrollment(self,account_id:str):
        if self.mfa_vault is None: raise ValueError('mfa_not_configured')
        ensure_enrollment_can_start(self.repo.get_mfa(account_id))
        secret=self.mfa_vault.new_secret(); x=MfaCredential(account_id,self.mfa_vault.encrypt(secret),False,self.now(),None); self.repo.save_mfa(x); self._ledger(account_id,'security.mfa.enrollment_started','account',account_id,{}); return secret
    @transactional
    def confirm_mfa(self,account_id:str,code:str,at:int|None=None):
        x=self.repo.get_mfa(account_id)
        verified=bool(x and self.mfa_vault is not None and self.mfa_vault.verify_code(self.mfa_vault.decrypt(x.encrypted_secret),code,at))
        ensure_enrollment_proven(x,verified)
        y=x.enable(self.now()); self.repo.save_mfa(y); self._ledger(account_id,'security.mfa.enabled','account',account_id,{}); return y
    @transactional
    def set_retention_policy(self, *, actor_id:str,institution_id:str,data_class:str,retention_days:int,policy_version:str):
        RetentionPolicy.ensure_duration_in_range(retention_days)
        if data_class in PERSONAL_ONLY: raise PermissionError('institution_cannot_govern_personal_space_retention')
        x=RetentionPolicy(str(uuid4()),institution_id,data_class,retention_days,policy_version,self.now(),actor_id); self.repo.save_retention(x); self._ledger(actor_id,'governance.retention.updated','retention_policy',x.id,{'institution_id':institution_id,'data_class':data_class,'days':retention_days,'policy_version':policy_version}); return x
    def _ledger(self,actor,action,typ,rid,meta):
        prev=self.repo.last_ledger_hash() or 'GENESIS'; at=self.now(); payload=json.dumps({'actor':actor,'action':action,'type':typ,'id':rid,'at':at.isoformat(),'previous':prev,'metadata':meta},sort_keys=True,separators=(',',':'))
        digest=hashlib.sha256(payload.encode()).hexdigest(); self.repo.save_ledger(SecurityLedgerEvent(str(uuid4()),actor,action,typ,rid,at,prev,digest,json.dumps(meta,sort_keys=True)))
