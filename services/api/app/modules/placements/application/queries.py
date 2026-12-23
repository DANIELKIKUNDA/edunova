"""Read side of placements: never writes."""
from app.modules.placements.application.ports import CampusAccess
from app.modules.placements.application.access import require_staff


class PlacementQueries:
    def __init__(self,repo,campus:CampusAccess,students):
        self.repo=repo;self.campus=campus;self.students=students
    def _staff(self,actor,i):require_staff(self.campus,i,actor)
    def get(self,actor,i,pid):
        p=self.repo.get(i,pid)
        if not p:raise ValueError('placement_not_found')
        if actor!=self.students.get(p.student_id).account_id:self._staff(actor,i)
        return p
    def logs(self,actor,i,pid):self.get(actor,i,pid);return self.repo.logs(pid)
