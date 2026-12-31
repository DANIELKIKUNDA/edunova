"""Write side of student finance: every method is one transaction."""
from dataclasses import replace
from uuid import uuid4

from app.modules.student_finance.application.access import P, require_right, student_of
from app.modules.access_control.application.ports import AccessRights
from app.modules.student_finance.application.ports import CampusAccess
from app.modules.student_finance.domain.model import *
from app.modules.student_finance.domain.policies import (
    allocate_oldest_first, allocate_payment, ensure_assessable, ensure_cash_can_be_taken,
    ensure_cash_session_open, ensure_credit_request, ensure_external_reference_replay,
    ensure_no_open_cash_session, ensure_payment_amount,
    ensure_payment_plan_request, ensure_reference_unused, ensure_registration_matches_schedule, ensure_manual_payment_method, ensure_cash_refund_allowed,
    ensure_sponsor_usable, ensure_within_balance, schedule_installments, totals_by_currency, payment_plan_currency,
)
from app.shared.application.ports.unit_of_work import transactional


class StudentFinanceCommands:
 def __init__(self,repo,campus,structure:CampusAccess,student_repo,unit_of_work,now,rights:AccessRights,audit=None):self.rights=rights;self.repo=repo;self.campus=campus;self.structure=structure;self.student_repo=student_repo;self.unit_of_work=unit_of_work;self.now=now;self.audit=audit
 def _auth(self,a,i,permission):
  self.campus.ensure_writable(i);return require_right(self.campus,self.rights,i,a,permission)
 def _student(self,i,sid):return student_of(self.student_repo,i,sid)
 def _balance(self,student_id,currency):
  # Locked first: two concurrent credits cannot both spend the same balance.
  self.repo.lock_student_account(student_id)
  return totals_by_currency(self.repo.ledger(student_id))[2].get(currency,0)
 def _audit(self,a,action,eid,meta=None):
  if self.audit:self.audit.write(actor_id=a,action=action,entity_type='student_finance',entity_id=eid,metadata=meta or {})
 def _apply_credit(self,a,i,student_id,amount_minor,currency,kind,reference,note):
  # A credit settles charges, so the student can no longer be asked to pay them.
  entries=[]
  for charge,part in allocate_oldest_first(self.repo.charges(student_id),amount_minor,currency):
   self.repo.update_charge_paid(charge.id,charge.paid_minor+part)
   e=LedgerEntry(uuid4().hex,i,student_id,kind,part,currency,reference,charge.id,a,note,self.now());self.repo.add_ledger(e);entries.append(e)
  return replace(entries[0],amount_minor=amount_minor,charge_id=entries[0].charge_id if len(entries)==1 else None)
 @transactional
 def create_schedule(self,a,i,program_unit_id,academic_year_id,name,currency='CDF'):
  self._auth(a,i,P.FINANCE_SCHEDULES);u=self.structure.unit(i,program_unit_id);y=self.structure.period(i,academic_year_id)
  x=FeeSchedule.draft(uuid4().hex,i,program_unit_id,academic_year_id,name,currency,a,self.now(),program=u,academic_year=y);self.repo.save_schedule(x);return x
 @transactional
 def add_fee(self,a,i,schedule_id,code,label,amount_minor,due_on=None,mandatory=True,installment_no=1):
  self._auth(a,i,P.FINANCE_SCHEDULES);s=self.repo.schedule(schedule_id)
  if not s or s.institution_id!=i:raise ValueError('finance_schedule_not_found')
  x=s.new_fee(uuid4().hex,code,label,amount_minor,due_on,mandatory,installment_no);self.repo.add_item(x);return x
 @transactional
 def publish(self,a,i,sid):
  self._auth(a,i,P.FINANCE_SCHEDULES_PUBLISH);s=self.repo.schedule(sid)
  if not s or s.institution_id!=i:raise ValueError('finance_schedule_not_found')
  x=s.publish(self.repo.items(sid),self.now())
  if x is s:return s
  self.repo.save_schedule(x);self._audit(a,'finance.schedule.published',x.id);return x
 @transactional
 def assess(self,a,i,sid,student_id,registration_id):
  self._auth(a,i,P.FINANCE_ASSESS);s=self.repo.schedule(sid);student=self._student(i,student_id);reg=self.student_repo.registration(student_id,s.academic_year_id) if s else None
  ensure_assessable(s,i)
  ensure_registration_matches_schedule(student,s,reg,registration_id)
  existing={c.fee_item_id:c for c in self.repo.charges(student_id) if c.registration_id==registration_id};out=[]
  for f in self.repo.items(s.id):
   if f.id in existing:out.append(existing[f.id]);continue
   c=StudentCharge(uuid4().hex,i,student_id,registration_id,f.id,f.code,f.label,f.amount_minor,0,s.currency,f.due_on,ChargeState.OPEN,self.now());self.repo.add_charge(c);self.repo.add_ledger(LedgerEntry(uuid4().hex,i,student_id,TxKind.CHARGE,f.amount_minor,s.currency,'CHG-'+c.id,c.id,a,f.label,self.now()));out.append(c)
  return tuple(out)
 @transactional
 def payment(self,a,i,student_id,amount_minor,currency,method,external_reference=None,note=None,internal=False):
  if not internal:self._auth(a,i,P.FINANCE_COLLECT);ensure_manual_payment_method(method,external_reference)
  self._student(i,student_id)
  ensure_payment_amount(amount_minor)
  old=self.repo.receipt_by_external(i,external_reference) if external_reference else None
  if old:
   ensure_external_reference_replay(old,student_id,amount_minor,currency,method)
   return old
  if method=='cash':ensure_cash_can_be_taken(self.repo.open_cash_session_for_update(i,a),currency)
  # SQL-backed finance posts the receipt, allocations and ledger atomically.
  # In-memory test repositories retain the legacy interface.
  if callable(getattr(type(self.repo),'post_payment_atomic',None)):
   now=self.now();rid=uuid4().hex
   receipt=FinanceReceipt.issue(rid,i,student_id,amount_minor,currency,method,external_reference,a,now)
   posted=self.repo.post_payment_atomic(receipt,note)
   self._audit(a,'finance.payment.posted',posted.id,{'amount_minor':amount_minor,'currency':currency})
   return posted
  allocations=allocate_payment(self.repo.charges(student_id),amount_minor,currency)
  now=self.now();rid=uuid4().hex;r=FinanceReceipt.issue(rid,i,student_id,amount_minor,currency,method,external_reference,a,now);self.repo.add_receipt(r)
  for c,alloc in allocations:
   self.repo.update_charge_paid(c.id,c.paid_minor+alloc);self.repo.add_ledger(LedgerEntry(uuid4().hex,i,student_id,TxKind.PAYMENT,alloc,currency,r.reference,c.id,a,note,now))
  self._audit(a,'finance.payment.posted',r.id,{'amount_minor':amount_minor,'currency':currency});return r
 @transactional
 def credit(self,a,i,student_id,amount_minor,currency,kind,reference,note):
  self._auth(a,i,P.FINANCE_CREDITS);self._student(i,student_id);k=TxKind(kind)
  ensure_credit_request(k,amount_minor,note)
  ensure_within_balance(amount_minor,self._balance(student_id,currency))
  ensure_reference_unused(self.repo.ledger(student_id),reference,k)
  e=self._apply_credit(a,i,student_id,amount_minor,currency,k,reference,note);self._audit(a,'finance.credit.posted',e.id,{'kind':k.value});return e
 @transactional
 def refund(self,a,i,receipt_id,reason):
  self._auth(a,i,P.FINANCE_REFUND);r=self.repo.receipt(receipt_id)
  if not r or r.institution_id!=i:raise ValueError('finance_receipt_not_found')
  session=self.repo.open_cash_session_for_update(i,a)
  self.repo.lock_student_account(r.student_id);r=self.repo.receipt(receipt_id)
  r.ensure_refundable(reason)
  ensure_cash_refund_allowed(r,a,session)
  # Refund is append-only: original payment remains; offset entries reopen allocated charges.
  payments=[e for e in self.repo.ledger(r.student_id) if e.reference==r.reference and e.kind==TxKind.PAYMENT]
  for e in payments:
   c=next(x for x in self.repo.charges(r.student_id) if x.id==e.charge_id);self.repo.update_charge_paid(c.id,max(0,c.paid_minor-e.amount_minor));self.repo.add_ledger(LedgerEntry(uuid4().hex,i,r.student_id,TxKind.REFUND,e.amount_minor,r.currency,'RFND-'+r.reference,e.charge_id,a,reason,self.now()))
  self.repo.reverse_receipt(r.id);self._audit(a,'finance.refund.posted',r.id,{'reason':reason});return self.repo.receipt(r.id)
 @transactional
 def open_cash(self,a,i,currency='CDF',opening_float_minor=0):
  self._auth(a,i,P.FINANCE_CASH_OPEN)
  CashSession.ensure_valid_opening(currency,opening_float_minor)
  ensure_no_open_cash_session(self.repo.open_cash_session(i,a))
  x=CashSession(uuid4().hex,i,a,currency,opening_float_minor,CashState.OPEN,self.now(),None,None,None,None,None);self.repo.add_cash_session(x);self._audit(a,'finance.cash.opened',x.id);return x
 @transactional
 def close_cash(self,a,i,counted_minor,note=None):
  self._auth(a,i,P.FINANCE_CASH_CLOSE);x=self.repo.open_cash_session_for_update(i,a)
  ensure_cash_session_open(x)
  x.ensure_valid_count(counted_minor)
  now=self.now();cash=sum(r.amount_minor for r in self.repo.cash_receipts(i,a,x.opened_at,now))
  y=x.close(counted_minor,cash,note,now);self.repo.save_cash_session(y);self._audit(a,'finance.cash.closed',y.id,{'variance_minor':y.variance_minor});return y
 @transactional
 def create_sponsor(self,a,i,name,reference,currency,ceiling_minor,valid_from,valid_until):
  self._auth(a,i,P.FINANCE_SPONSORS)
  x=SponsorAgreement.agree(uuid4().hex,i,name,reference,currency,ceiling_minor,valid_from,valid_until,a,self.now());self.repo.add_sponsor(x);self._audit(a,'finance.sponsor.created',x.id);return x
 @transactional
 def sponsor_student(self,a,i,agreement_id,student_id,amount_minor,note):
  self._auth(a,i,P.FINANCE_SPONSORS_APPLY);self._student(i,student_id);x=self.repo.sponsor_for_update(agreement_id);today=self.now().date()
  ensure_sponsor_usable(x,i,today)
  x.ensure_can_cover(amount_minor,note)
  ensure_within_balance(amount_minor,self._balance(student_id,x.currency))
  e=self._apply_credit(a,i,student_id,amount_minor,x.currency,TxKind.SPONSOR,f'{x.reference}/{uuid4().hex[:8]}',note);self.repo.save_sponsor(x.consume(amount_minor));self._audit(a,'finance.sponsor.applied',e.id);return e
 @transactional
 def create_payment_plan(self,a,i,student_id,registration_id,name,reason,lines):
  self._auth(a,i,P.FINANCE_PLANS);self._student(i,student_id)
  self.repo.lock_student_account(student_id)
  ensure_payment_plan_request(self.repo.plan_for_registration(registration_id),reason,lines)
  charges=[c for c in self.repo.charges(student_id) if c.registration_id==registration_id and not c.is_fully_paid]
  currency=payment_plan_currency(charges)
  normalized=schedule_installments(lines,charges,lambda:uuid4().hex)
  p=PaymentPlan(uuid4().hex,i,student_id,registration_id,name.strip(),a,reason.strip(),self.now(),currency);normalized=[replace(x,plan_id=p.id) for x in normalized];self.repo.add_plan(p,normalized);self._audit(a,'finance.payment_plan.created',p.id);return p,tuple(normalized)
