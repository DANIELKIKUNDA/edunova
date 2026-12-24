from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

# Data of a learner's personal space: no institution reads or governs it.
PERSONAL_ONLY_DATA = frozenset({'tutor_conversation','private_document','personal_study_activity','personal_note'})
# Campus roles (their string values) that set an institution's retention policy.
RETENTION_GOVERNOR_ROLES = frozenset({'owner','rector','admin'})

def is_personal_only(data_class) -> bool:
    return data_class in PERSONAL_ONLY_DATA

class ConsentState(StrEnum):
    GRANTED='granted'; WITHDRAWN='withdrawn'
class PrivacyRequestKind(StrEnum):
    EXPORT='export'; DELETE='delete'; ANONYMIZE='anonymize'
class PrivacyRequestState(StrEnum):
    REQUESTED='requested'; PROCESSING='processing'; COMPLETED='completed'; REJECTED='rejected'

@dataclass(frozen=True)
class ConsentRecord:
    id:str; account_id:str; purpose:str; policy_version:str; state:ConsentState; recorded_at:datetime; source:str='user'

    @property
    def is_granted(self):
        return self.state==ConsentState.GRANTED

    @classmethod
    def record(cls,id,account_id,purpose,policy_version,granted,recorded_at,source):
        """A consent always names what it covers and which policy text was shown."""
        if not purpose.strip() or not policy_version.strip(): raise ValueError('purpose_and_policy_version_required')
        return cls(id,account_id,purpose.strip(),policy_version.strip(),ConsentState.GRANTED if granted else ConsentState.WITHDRAWN,recorded_at,source)
@dataclass(frozen=True)
class PrivacyRequest:
    id:str; account_id:str; kind:PrivacyRequestKind; state:PrivacyRequestState; requested_at:datetime; completed_at:datetime|None=None
@dataclass(frozen=True)
class SecurityLedgerEvent:
    id:str; actor_id:str|None; action:str; resource_type:str; resource_id:str; occurred_at:datetime; previous_hash:str; event_hash:str; metadata_json:str='{}'
@dataclass(frozen=True)
class RetentionPolicy:
    id:str; institution_id:str; data_class:str; retention_days:int; policy_version:str; updated_at:datetime; updated_by:str

    @staticmethod
    def ensure_duration_in_range(retention_days):
        if retention_days < 1 or retention_days > 3650: raise ValueError('retention_days_out_of_range')
@dataclass(frozen=True)
class MfaCredential:
    account_id:str; encrypted_secret:str; enabled:bool; created_at:datetime; verified_at:datetime|None=None

    def enable(self,now):
        return replace(self,enabled=True,verified_at=now)


def ensure_enrollment_can_start(credential):
    """Starting over would switch an enabled MFA off without any proof."""
    if credential and credential.enabled: raise ValueError('mfa_already_enabled')


def ensure_enrollment_proven(credential, code_verified):
    """MFA is enabled only after a code from the enrolled secret was verified."""
    if not credential or not code_verified: raise ValueError('invalid_mfa_code')


def next_ledger_time(now, previous):
    """The ledger is read back in time order, so each event is strictly later than its predecessor."""
    return now if previous is None else max(now, (previous + timedelta(microseconds=1)).astimezone(now.tzinfo))
