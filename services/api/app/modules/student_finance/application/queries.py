"""Read side of student finance: nothing here writes."""
from app.modules.student_finance.application.access import P, require_right, student_of
from app.modules.access_control.application.ports import AccessRights
from app.modules.student_finance.domain.policies import aged_balances, totals_by_currency, may_read_own_finance, aging_by_currency, recovery_by_student


class StudentFinanceQueries:
 def __init__(self,repo,campus,student_repo,now,rights:AccessRights,receipt_renderer=None):self.rights=rights;self.repo=repo;self.campus=campus;self.student_repo=student_repo;self.now=now;self.receipt_renderer=receipt_renderer
 def _auth(self,a,i,permission):
  self.campus.ensure_writable(i);return require_right(self.campus,self.rights,i,a,permission)
 def _student(self,i,sid):return student_of(self.student_repo,i,sid)
 def statement(self,a,i,student_id):
  st=self._student(i,student_id)
  self.campus.ensure_writable(i);self.campus.membership(a,i)
  if not may_read_own_finance(a,st):self._auth(a,i,P.FINANCE_STUDENT_VIEW)
  charges=self.repo.charges(student_id);ledger=self.repo.ledger(student_id);debits_by,credits_by,balances=totals_by_currency(ledger);currencies=sorted(balances)
  single=currencies[0] if len(currencies)==1 else None;return {'student':st,'charges':charges,'ledger':ledger,'debits_minor':debits_by.get(single,0) if single else None,'credits_minor':credits_by.get(single,0) if single else None,'balance_minor':balances.get(single,0) if single else None,'balances_by_currency':balances}
 def aging(self,a,i,student_id):
  self._auth(a,i,P.FINANCE_STUDENT_VIEW);self._student(i,student_id);today=self.now().date()
  return aged_balances(self.repo.charges(student_id),today)
 
 def board(self,a,i):
  actor=self._auth(a,i,P.FINANCE_VIEW)
  return {'students':self.student_repo.list_by_institution(i),
          'recovery':recovery_by_student(self.repo.institution_charges(i),self.now().date()),
          'schedules':self.repo.schedules(i),'cash_sessions':self.repo.cash_sessions(i,a if not actor.allows(P.FINANCE_DRAWERS) else None),
          'sponsors':self.repo.sponsors(i),'open_cash_session':self.repo.open_cash_session(i,a)}

 def schedule_detail(self,a,i,sid):
  self._auth(a,i,P.FINANCE_VIEW)
  schedule=self.repo.schedule(sid)
  if not schedule or schedule.institution_id!=i:raise ValueError('finance_schedule_not_found')
  return {'schedule':schedule,'items':self.repo.items(sid)}

 def student_detail(self,a,i,sid):
  statement=self.statement(a,i,sid)
  regs=self.student_repo.registrations(sid)
  return {**statement,'registrations':regs,'receipts':self.repo.receipts(i,sid),
          'aging_by_currency':aging_by_currency(statement['charges'],self.now().date()),
          'payment_plans':tuple({'plan':p,'lines':self.repo.plan_lines(p.id)} for p in self.repo.student_plans(i,sid))}

 def my_details(self,a,i):
  self.campus.ensure_writable(i);self.campus.membership(a,i)
  student=self.student_repo.by_account(i,a)
  if not student:raise ValueError('finance_student_not_found')
  return self.student_detail(a,i,student.id)

 def receipt_pdf(self,a,i,rid):
  self.campus.ensure_writable(i);self.campus.membership(a,i)
  receipt=self.repo.receipt(rid)
  if not receipt or receipt.institution_id!=i:raise ValueError('finance_receipt_not_found')
  student=self._student(i,receipt.student_id)
  if not may_read_own_finance(a,student):self._auth(a,i,P.FINANCE_RECEIPTS)
  institution=self.campus.institution(a,i)
  return receipt.reference,self.receipt_renderer(receipt,student,institution)
