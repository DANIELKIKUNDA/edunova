"""Read side of placements: never writes."""
from app.modules.access_control.application.contracts import Permission as P
from app.modules.placements.application.ports import CampusAccess
from app.modules.placements.application.access import require_right


class PlacementQueries:
    def __init__(self,repo,campus:CampusAccess,students):
        self.repo=repo;self.campus=campus;self.students=students
    def _may(self,actor,i,permission,student):require_right(self.campus,i,actor,permission,student)
    def get(self,actor,i,pid):
        p=self.repo.get(i,pid)
        if not p:raise ValueError('placement_not_found')
        student=self.students.get(p.student_id)
        if actor!=student.account_id:self._may(actor,i,P.PLACEMENTS_VIEW,student)
        return p
    def logs(self,actor,i,pid):self.get(actor,i,pid);return self.repo.logs(pid)
