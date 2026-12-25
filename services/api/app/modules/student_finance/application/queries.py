"""Read side of student finance: nothing here writes."""
from app.modules.student_finance.application.access import FINANCE_READ, student_of
from app.modules.student_finance.domain.policies import aged_balances, totals_by_currency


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
  self._auth(a,i);self._student(i,student_id);today=self.now().date()
  return aged_balances(self.repo.charges(student_id),today)
