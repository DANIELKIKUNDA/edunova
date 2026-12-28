from dataclasses import dataclass,replace
from datetime import date,datetime
from enum import StrEnum
class ScheduleState(StrEnum): DRAFT='draft';PUBLISHED='published';RETIRED='retired'
class ChargeState(StrEnum): OPEN='open';PARTIAL='partial';PAID='paid';VOID='void'
class TxKind(StrEnum): CHARGE='charge';PAYMENT='payment';SCHOLARSHIP='scholarship';DISCOUNT='discount';SPONSOR='sponsor';REFUND='refund';REVERSAL='reversal'
class CashState(StrEnum): OPEN='open';CLOSED='closed'
class SponsorState(StrEnum): DRAFT='draft';ACTIVE='active';CLOSED='closed'
SUPPORTED_CURRENCIES=frozenset({'CDF','USD'})
def charge_state(amount_minor,paid_minor):
 """A charge is paid once covered, partial as soon as something was paid."""
 return ChargeState.PAID if paid_minor>=amount_minor else ChargeState.PARTIAL if paid_minor else ChargeState.OPEN
@dataclass(frozen=True)
class FeeSchedule:
 id:str;institution_id:str;program_unit_id:str;academic_year_id:str;name:str;currency:str;state:ScheduleState;row_version:int;created_by:str;created_at:datetime;published_at:datetime|None

 @staticmethod
 def draft(id,institution_id,program_unit_id,academic_year_id,name,currency,created_by,now,*,program,academic_year):
  if not program or program.kind!='program' or not academic_year or not academic_year.active:raise ValueError('finance_program_year_required')
  if currency not in SUPPORTED_CURRENCIES:raise ValueError('finance_currency_unsupported')
  return FeeSchedule(id,institution_id,program_unit_id,academic_year_id,name.strip(),currency,ScheduleState.DRAFT,1,created_by,now,None)
 def new_fee(self,id,code,label,amount_minor,due_on,mandatory,installment_no):
  """Fees are added to drafts only."""
  if self.state!=ScheduleState.DRAFT:raise ValueError('finance_published_schedule_immutable')
  if amount_minor<=0 or installment_no<1:raise ValueError('finance_invalid_fee')
  return FeeItem(id,self.id,code.strip().upper(),label.strip(),amount_minor,due_on,mandatory,installment_no)
 def publish(self,items,now):
  """Publishing twice returns the schedule unchanged."""
  if not items:raise ValueError('finance_schedule_items_required')
  if self.state==ScheduleState.PUBLISHED:return self
  if self.state!=ScheduleState.DRAFT:raise ValueError('finance_schedule_not_publishable')
  return replace(self,state=ScheduleState.PUBLISHED,row_version=self.row_version+1,published_at=now)
@dataclass(frozen=True)
class FeeItem:
 id:str;schedule_id:str;code:str;label:str;amount_minor:int;due_on:date|None;mandatory:bool;installment_no:int
@dataclass(frozen=True)
class StudentCharge:
 id:str;institution_id:str;student_id:str;registration_id:str;fee_item_id:str;code:str;label:str;amount_minor:int;paid_minor:int;currency:str;due_on:date|None;state:ChargeState;created_at:datetime

 @property
 def is_fully_paid(self):
  return self.state==ChargeState.PAID
@dataclass(frozen=True)
class LedgerEntry:
 id:str;institution_id:str;student_id:str;kind:TxKind;amount_minor:int;currency:str;reference:str;charge_id:str|None;actor_id:str;note:str|None;created_at:datetime
@dataclass(frozen=True)
class FinanceReceipt:
 id:str;institution_id:str;student_id:str;reference:str;amount_minor:int;currency:str;payment_method:str;external_reference:str|None;issued_by:str;issued_at:datetime;reversed:bool=False

 @staticmethod
 def issue(id,institution_id,student_id,amount_minor,currency,payment_method,external_reference,issued_by,now):
  """The receipt number derives from its identifier."""
  return FinanceReceipt(id,institution_id,student_id,'RCT-'+id[:12].upper(),amount_minor,currency,payment_method,external_reference,issued_by,now,False)

 def ensure_refundable(self,reason):
  if self.reversed:raise ValueError('finance_receipt_already_reversed')
  if not reason or not reason.strip():raise ValueError('finance_refund_reason_required')
@dataclass(frozen=True)
class CashSession:
 id:str;institution_id:str;cashier_id:str;currency:str;opening_float_minor:int;state:CashState;opened_at:datetime;closed_at:datetime|None;expected_minor:int|None;counted_minor:int|None;variance_minor:int|None;close_note:str|None

 @staticmethod
 def ensure_valid_opening(currency,opening_float_minor):
  if currency not in SUPPORTED_CURRENCIES or opening_float_minor<0:raise ValueError('finance_invalid_cash_opening')
 def ensure_valid_count(self,counted_minor):
  if counted_minor<0:raise ValueError('finance_invalid_cash_count')
 def close(self,counted_minor,cash_received_minor,note,now):
  """A difference between counted and expected cash must be explained."""
  self.ensure_valid_count(counted_minor)
  expected=self.opening_float_minor+cash_received_minor;variance=counted_minor-expected
  if variance and (not note or not note.strip()):raise ValueError('finance_cash_variance_reason_required')
  return replace(self,state=CashState.CLOSED,closed_at=now,expected_minor=expected,counted_minor=counted_minor,variance_minor=variance,close_note=note)
@dataclass(frozen=True)
class SponsorAgreement:
 id:str;institution_id:str;name:str;reference:str;currency:str;ceiling_minor:int;used_minor:int;valid_from:date;valid_until:date;state:SponsorState;created_by:str;created_at:datetime

 @staticmethod
 def agree(id,institution_id,name,reference,currency,ceiling_minor,valid_from,valid_until,created_by,now):
  if ceiling_minor<=0 or valid_until<valid_from or currency not in SUPPORTED_CURRENCIES:raise ValueError('finance_invalid_sponsor_agreement')
  return SponsorAgreement(id,institution_id,name.strip(),reference.strip(),currency,ceiling_minor,0,valid_from,valid_until,SponsorState.ACTIVE,created_by,now)
 def ensure_can_cover(self,amount_minor,note):
  if amount_minor<=0 or self.used_minor+amount_minor>self.ceiling_minor:raise ValueError('finance_sponsor_ceiling_exceeded')
  if not note or not note.strip():raise ValueError('finance_sponsor_reason_required')
 def consume(self,amount_minor):
  return replace(self,used_minor=self.used_minor+amount_minor)
@dataclass(frozen=True)
class PaymentPlan:
 id:str;institution_id:str;student_id:str;registration_id:str;name:str;approved_by:str;reason:str;created_at:datetime;currency:str|None=None
@dataclass(frozen=True)
class PaymentPlanLine:
 id:str;plan_id:str;sequence_no:int;amount_minor:int;due_on:date
