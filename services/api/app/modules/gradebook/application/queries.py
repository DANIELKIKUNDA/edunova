"""Read side of the gradebook: nothing here writes."""
from app.modules.gradebook.application.access import GradebookAccess
from app.modules.gradebook.domain.model import *
from app.modules.gradebook.domain.policies import compute_result


class GradebookQueries:
 def __init__(self,repo,access:GradebookAccess):self.repo=repo;self.access=access
 def result(self,a,i,gid,student=None):
  g=self.repo.gradebook(i,gid)
  if not g:raise ValueError('gradebook_not_found')
  stu=student or a
  if student:self.access.staff(a,i,g.offering_id)
  else:self.access.student(a,i,g.offering_id)
  if not student and g.state!=GradebookState.PUBLISHED:raise PermissionError('gradebook_results_not_published')
  return compute_result(g,self.repo.components(g.id),self.repo.marks(g.id,stu),stu)
