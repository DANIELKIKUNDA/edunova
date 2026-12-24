from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
class PaymentStatus(StrEnum): PENDING='pending';SUCCEEDED='succeeded';FAILED='failed';EXPIRED='expired';CANCELLED='cancelled'
@dataclass(frozen=True)
class PaymentIntent:
 id:str;institution_id:str;student_id:str;amount_minor:int;currency:str;provider:str;payer_msisdn:str;idempotency_key:str;merchant_reference:str;provider_reference:str|None;status:PaymentStatus;created_by:str;created_at:datetime;updated_at:datetime;expires_at:datetime;failure_code:str|None;receipt_id:str|None

 @staticmethod
 def ensure_valid_request(amount_minor,currency,provider,idempotency_key,payer_msisdn):
  if amount_minor<=0 or currency not in {'CDF','USD'} or provider not in {'sandbox','orange_money','airtel_money'}:raise ValueError('payment_invalid_request')
  if not idempotency_key.strip() or not payer_msisdn.strip():raise ValueError('payment_idempotency_and_msisdn_required')
 @staticmethod
 def initiate(id,institution_id,student_id,amount_minor,currency,provider,payer_msisdn,idempotency_key,balance,created_by,now):
  """A payment can never exceed what the student still owes in that currency."""
  if amount_minor>balance:raise ValueError('payment_exceeds_student_balance')
  return PaymentIntent(id,institution_id,student_id,amount_minor,currency,provider,payer_msisdn,idempotency_key,'PAY-'+id[:16].upper(),None,PaymentStatus.PENDING,created_by,now,now,now+timedelta(minutes=30),None,None)
 @staticmethod
 def reports_success(status):
  return status=='succeeded'
 @staticmethod
 def reports_failure(status):
  return status=='failed'
 @staticmethod
 def ensure_callback_outcome(status):
  if status not in {'succeeded','failed'}:raise ValueError('payment_callback_status_invalid')
 def succeeded(self,provider_reference,receipt_id,now):
  return replace(self,status=PaymentStatus.SUCCEEDED,provider_reference=provider_reference,receipt_id=receipt_id,updated_at=now)
 def failed(self,provider_reference,failure_code,now):
  return replace(self,status=PaymentStatus.FAILED,provider_reference=provider_reference,failure_code=failure_code or 'provider_failed',updated_at=now)
 def ensure_can_become(self,status):
  """A final state is never overwritten by a different one."""
  if self.status!=PaymentStatus.PENDING and self.status!=status:raise ValueError('payment_terminal_status_conflict')
 def finance_reference(self,provider_reference):
  """The finance receipt is keyed on the provider reference, else on ours."""
  return provider_reference or self.merchant_reference
 def is_due_for_expiry(self,now):
  expires=self.expires_at if self.expires_at.tzinfo else self.expires_at.replace(tzinfo=UTC)
  return self.status==PaymentStatus.PENDING and now>=expires
 def expired(self,now):
  return replace(self,status=PaymentStatus.EXPIRED,updated_at=now,failure_code='expired')
 def cancelled(self,reason,now):
  if self.status!=PaymentStatus.PENDING:raise ValueError('payment_only_pending_cancellable')
  if not reason or not reason.strip():raise ValueError('payment_cancel_reason_required')
  return replace(self,status=PaymentStatus.CANCELLED,updated_at=now,failure_code='cancelled:'+reason.strip()[:80])
 def agrees_with_provider(self,provider_status):
  if provider_status not in {'pending','succeeded','failed','expired','cancelled','not_found'}:raise ValueError('payment_provider_status_invalid')
  return (provider_status==self.status.value) or (provider_status=='not_found' and self.status in {PaymentStatus.FAILED,PaymentStatus.EXPIRED,PaymentStatus.CANCELLED})
@dataclass(frozen=True)
class ProviderEvent:
 id:str;provider:str;provider_event_id:str;payment_intent_id:str;provider_reference:str|None;status:str;payload_sha256:str;received_at:datetime;processed:bool

@dataclass(frozen=True)
class PaymentAttempt:
 id:str;payment_intent_id:str;provider:str;kind:str;attempt_no:int;outcome:str;detail:str|None;created_at:datetime

 @staticmethod
 def number_after(recorded):
  return int(recorded or 0)+1
@dataclass(frozen=True)
class ReconciliationRecord:
 id:str;payment_intent_id:str;provider:str;provider_reference:str|None;provider_status:str;local_status:str;matched:bool;note:str|None;checked_by:str;checked_at:datetime
