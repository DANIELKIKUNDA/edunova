"""Read side of research: never writes."""
from app.modules.research.domain.model import *
from app.modules.research.application.ports import CampusAccess
from app.modules.research.application.access import require_staff


class ResearchQueries:
 def __init__(self,repo,campus:CampusAccess,students):
  self.repo=repo;self.campus=campus;self.students=students
 def _staff(self,a,i):require_staff(self.campus,i,a)
 def get(self,a,i,pid):
  x=self.repo.get(i,pid)
  if not x:raise ValueError('research_not_found')
  st=self.students.get(x.student_id)
  if a!=st.account_id and a!=x.supervisor_account_id:self._staff(a,i)
  return x
