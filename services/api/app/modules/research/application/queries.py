"""Read side of research: never writes."""
from app.modules.access_control.application.contracts import Permission as P
from app.modules.research.domain.model import *
from app.modules.research.application.ports import CampusAccess
from app.modules.research.application.access import require_right


class ResearchQueries:
 def __init__(self,repo,campus:CampusAccess,students):
  self.repo=repo;self.campus=campus;self.students=students
 def _may(self,a,i,permission,student):require_right(self.campus,i,a,permission,student)
 def get(self,a,i,pid):
  x=self.repo.get(i,pid)
  if not x:raise ValueError('research_not_found')
  st=self.students.get(x.student_id)
  if a!=st.account_id and a!=x.supervisor_account_id:self._may(a,i,P.RESEARCH_VIEW,st)
  return x
