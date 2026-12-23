"""Read side of student finance: nothing here writes."""
from app.modules.student_finance.application.access import FINANCE_READ, student_of
from app.modules.student_finance.domain.policies import totals_by_currency


class StudentFinanceQueries:
 def __init__(self,repo,campus,student_repo,now):self.repo=repo;self.campus=campus;self.student_repo=student_repo;self.now=now
 def _auth(self,a,i):return self.campus.membership(a,i,FINANCE_READ)
 def _student(self,i,sid):return student_of(self.student_repo,i,sid)
 def statement(self,a,i,student_id):
  st=self._student(i,student_id)
  if a!=st.account_id:self._auth(a,i)
  charges=self.repo.charges(student_id);ledger=self.repo.ledger(student_id);debits_by,credits_by,balances=totals_by_currency(ledger);currencies=sorted(balances)
  single=currencies[0] if len(currencies)==1 else None;return {'student':st,'charges':charges,'ledger':ledger,'debits_minor':debits_by.get(single,0) if single else None,'credits_minor':credits_by.get(single,0) if single else None,'balance_minor':balances.get(single,0) if single else None,'balances_by_currency':balances}
 def aging(self,a,i,student_id):
  self._auth(a,i);self._student(i,student_id);today=self.now().date();b={'current':0,'1_30':0,'31_60':0,'61_90':0,'90_plus':0}
  for c in self.repo.charges(student_id):
   rem=c.amount_minor-c.paid_minor
   if rem<=0:continue
   days=(today-c.due_on).days if c.due_on else 0
   k='current' if days<=0 else '1_30' if days<=30 else '31_60' if days<=60 else '61_90' if days<=90 else '90_plus';b[k]+=rem
  return b
