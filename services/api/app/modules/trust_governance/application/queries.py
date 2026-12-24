"""Read side of trust_governance: never writes."""
from __future__ import annotations
from datetime import datetime
from uuid import uuid4
import hashlib, json
from app.modules.trust_governance.application.ports import MfaVault
from app.modules.trust_governance.domain.model import *

PERSONAL_ONLY={'tutor_conversation','private_document','personal_study_activity','personal_note'}


class TrustGovernanceQueries:
    def __init__(self, repo, now, mfa_vault:MfaVault|None=None): self.repo=repo; self.now=now; self.mfa_vault=mfa_vault
    def consent_history(self, account_id): return self.repo.list_consents(account_id)
    def institutional_access_allowed(self, *, resource_type:str, institutional_context:bool)->bool:
        return institutional_context and resource_type not in PERSONAL_ONLY
    def assert_institutional_access(self, *, resource_type:str, institutional_context:bool):
        if not self.institutional_access_allowed(resource_type=resource_type,institutional_context=institutional_context): raise PermissionError('personal_space_isolation')
    def verify_mfa(self,account_id:str,code:str,at:int|None=None)->bool:
        x=self.repo.get_mfa(account_id); return bool(x and x.enabled and self.mfa_vault and self.mfa_vault.verify_code(self.mfa_vault.decrypt(x.encrypted_secret),code,at))
    def mfa_enabled(self,account_id:str)->bool:
        x=self.repo.get_mfa(account_id); return bool(x and x.enabled)
    def latest_consent(self, account_id:str,purpose:str):
        items=[x for x in self.repo.list_consents(account_id) if x.purpose==purpose]
        return items[-1] if items else None
    def external_ai_allowed(self, account_id:str)->bool:
        x=self.latest_consent(account_id,'external_ai'); return bool(x and x.state==ConsentState.GRANTED)
    def verify_ledger(self):
        prev='GENESIS'
        for e in self.repo.list_ledger():
            if e.previous_hash != prev: return False
            meta=json.loads(e.metadata_json); payload=json.dumps({'actor':e.actor_id,'action':e.action,'type':e.resource_type,'id':e.resource_id,'at':e.occurred_at.isoformat(),'previous':e.previous_hash,'metadata':meta},sort_keys=True,separators=(',',':'))
            if hashlib.sha256(payload.encode()).hexdigest()!=e.event_hash: return False
            prev=e.event_hash
        return True
