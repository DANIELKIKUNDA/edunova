"""Write side of payment_gateway: each command is one transaction."""
from app.shared.application.ports.unit_of_work import transactional
from hashlib import sha256
from hmac import compare_digest,new as hmac_new
from json import dumps
from uuid import uuid4
from app.modules.payment_gateway.domain.model import *
from app.modules.payment_gateway.domain.policies import callback_already_settled, ensure_pollable, ensure_same_event, ensure_same_request
from app.modules.student_finance.application.access import P,require_right


class PaymentGatewayCommands:
 def __init__(self, queries, unit_of_work, repo,finance,finance_queries,student_repo,campus,now,audit=None,secrets=None):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo;self.finance=finance;self.finance_queries=finance_queries;self.student_repo=student_repo;self.campus=campus;self.now=now;self.audit=audit;self.secrets=dict(secrets or {})
 def _audit(self,a,action,eid,meta=None):
  if self.audit:self.audit.write(actor_id=a,action=action,entity_type='payment_gateway',entity_id=eid,metadata=meta or {})
 def initiate(self,a,i,student_id,amount_minor,currency,provider,payer_msisdn,idempotency_key):
  st=self.student_repo.get(student_id)
  if not st or st.institution_id!=i:raise ValueError('payment_student_not_found')
  self.campus.ensure_writable(i);self.campus.membership(a,i)
  if a!=st.account_id:require_right(self.campus,self.finance_queries.rights,i,a,P.FINANCE_ONLINE_START)
  PaymentIntent.ensure_valid_request(amount_minor,currency,provider,idempotency_key,payer_msisdn)
  # A sandbox intent may only exist where its signed callback is configured.
  if provider not in self.secrets:raise PermissionError('payment_provider_not_configured')
  old=self.repo.by_idempotency(i,idempotency_key)
  if old:
   ensure_same_request(old,student_id,amount_minor,currency,provider,payer_msisdn)
   return old
  balance=self.finance_queries.statement(a,i,student_id)['balances_by_currency'].get(currency,0)
  x=PaymentIntent.initiate(uuid4().hex,i,student_id,amount_minor,currency,provider,payer_msisdn,idempotency_key,balance,a,self.now());self.repo.save(x);self._audit(a,'payment.initiated',x.id,{'provider':provider});return x
 def callback(self,provider,event_id,intent_id,status,provider_reference,payload,signature):
  # Reject unsupported outcomes before persisting a provider event.
  PaymentIntent.ensure_callback_outcome(status)
  if provider not in self.secrets:raise PermissionError('payment_provider_not_configured')
  envelope={'event_id':event_id,'intent_id':intent_id,'status':status,'provider_reference':provider_reference,'payload':payload};raw=dumps(envelope,sort_keys=True,separators=(',',':')).encode();expected=hmac_new(self.secrets[provider].encode(),raw,'sha256').hexdigest()
  if not compare_digest(expected,signature):raise PermissionError('payment_callback_signature_invalid')
  # SQL repositories settle the callback and its finance receipt in one transaction.
  finance_repo=getattr(self.finance,'repo',None)
  if callable(getattr(type(self.repo),'settle_callback_atomic',None)) and callable(getattr(type(finance_repo),'post_payment_atomic',None)):
   result=self.repo.settle_callback_atomic(provider,event_id,intent_id,status,provider_reference,sha256(raw).hexdigest(),str(payload.get('failure_code') or 'provider_failed') if PaymentIntent.reports_failure(status) else None,finance_repo,self.now())
   self._audit('provider:'+provider,'payment.'+result.status.value,result.id)
   return result
  old_event=self.repo.event(provider,event_id)
  if old_event:
   ensure_same_event(old_event,intent_id,sha256(raw).hexdigest())
   return self.repo.get(intent_id)
  x=self.repo.get(intent_id)
  if not x or x.provider!=provider:raise ValueError('payment_intent_not_found')
  if callback_already_settled(x,status):return x
  self.repo.add_event(ProviderEvent(uuid4().hex,provider,event_id,intent_id,provider_reference,status,sha256(raw).hexdigest(),self.now(),False))
  now=self.now();self.repo.add_attempt(PaymentAttempt(uuid4().hex,x.id,provider,'callback',self.repo.next_attempt_no(x.id),status,str(provider_reference or ''),now))
  if PaymentIntent.reports_success(status):
   # Provider success is the only event allowed to create a finance receipt.
   receipt=self.finance.payment('provider:'+provider,x.institution_id,x.student_id,x.amount_minor,x.currency,'mobile_money',x.finance_reference(provider_reference),'provider:'+provider,internal=True)
   x=x.succeeded(provider_reference,receipt.id,now)
  else:x=x.failed(provider_reference,str(payload.get('failure_code') or 'provider_failed'),now)
  self.repo.save(x);self.repo.mark_event(provider,event_id);self._audit('provider:'+provider,'payment.'+x.status.value,x.id);return x
 @transactional
 def expire(self,intent_id):
  x=self.repo.get(intent_id)
  if not x:raise ValueError('payment_intent_not_found')
  if x.is_due_for_expiry(self.now()):x=x.expired(self.now());self.repo.save(x)
  return x
 @transactional
 def cancel(self,a,i,intent_id,reason):
  self.campus.ensure_writable(i);self.campus.membership(a,i)
  x=self.repo.get(intent_id)
  if x and a!=x.created_by:require_right(self.campus,self.finance_queries.rights,i,a,P.FINANCE_ONLINE_CANCEL)
  if not x or x.institution_id!=i:raise ValueError('payment_intent_not_found')
  y=x.cancelled(reason,self.now());self.repo.save(y);self.repo.add_attempt(PaymentAttempt(uuid4().hex,x.id,x.provider,'cancel',self.repo.next_attempt_no(x.id),'cancelled',reason.strip()[:500],self.now()));self._audit(a,'payment.cancelled',x.id,{'reason':reason});return y
 def record_poll(self,a,i,intent_id,provider_status,provider_reference=None,detail=None):
  self.campus.ensure_writable(i);require_right(self.campus,self.finance_queries.rights,i,a,P.FINANCE_ONLINE_RECONCILE);x=self.repo.get(intent_id)
  if not x or x.institution_id!=i:raise ValueError('payment_intent_not_found')
  ensure_pollable(x,provider_status)
  at=PaymentAttempt(uuid4().hex,x.id,x.provider,'poll',self.repo.next_attempt_no(x.id),provider_status,(detail or '')[:500] or None,self.now());self.repo.add_attempt(at);self._audit(a,'payment.provider_polled',x.id,{'provider_status':provider_status})
  # A poll is evidence, not settlement authority. Success still requires authenticated provider callback.
  return at
 @transactional
 def reconcile(self,a,i,intent_id,provider_status,provider_reference=None,note=None):
  self.campus.ensure_writable(i);require_right(self.campus,self.finance_queries.rights,i,a,P.FINANCE_ONLINE_RECONCILE);x=self.repo.get(intent_id)
  if not x or x.institution_id!=i:raise ValueError('payment_intent_not_found')
  matched=x.agrees_with_provider(provider_status)
  r=ReconciliationRecord(uuid4().hex,x.id,x.provider,provider_reference or x.provider_reference,provider_status,x.status.value,matched,(note or '')[:500] or None,a,self.now());self.repo.add_reconciliation(r);self._audit(a,'payment.reconciled',x.id,{'matched':matched,'provider_status':provider_status,'local_status':x.status.value});return r
