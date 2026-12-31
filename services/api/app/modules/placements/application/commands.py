"""Write side of placements: every method is one transaction."""
from uuid import uuid4
from app.modules.access_control.application.contracts import Permission as P
from app.modules.placements.domain.model import Placement
from app.modules.placements.application.ports import CampusAccess
from app.modules.placements.application.access import require_right
from app.modules.placements.application.queries import PlacementQueries
from app.shared.application.ports.unit_of_work import transactional

class PlacementCommands:
    def __init__(self,repo,queries:PlacementQueries,campus:CampusAccess,students,unit_of_work,now,audit=None):
        self.repo=repo;self.queries=queries;self.campus=campus;self.students=students;self.unit_of_work=unit_of_work;self.now=now;self.audit=audit
    def _may(self,actor,i,permission,student):require_right(self.campus,i,actor,permission,student)
    def _record(self,actor,action,target):
        if self.audit:self.audit.record(actor_id=actor,action=action,target_type='placement',target_id=target,metadata={})
    @transactional
    def create(self,actor,i,student_id,academic_registration_id,host_name,supervisor_account_id,start_date,end_date):
        student=self.students.get(student_id)
        self._may(actor,i,P.PLACEMENTS_CREATE,student)
        Placement.ensure_student_eligible(student,i)
        Placement.ensure_active_registration(self.students.registrations(student_id),academic_registration_id,i)
        x=Placement.propose(uuid4().hex,i,student_id,academic_registration_id,host_name=host_name,supervisor=self.campus.active_member(i,supervisor_account_id),supervisor_account_id=supervisor_account_id,start_date=start_date,end_date=end_date,now=self.now())
        self.repo.create(x);self._record(actor,'placement.created',x.id);return x
    @transactional
    def transition(self,actor,i,pid,state,expected_version,reason):
        p=self.queries.get(actor,i,pid);self._may(actor,i,P.PLACEMENTS_TRANSITION,self.students.get(p.student_id))
        q=p.transition(state,expected_version,reason,self.now());target=q.state;self.repo.transition(q,expected_version);self._record(actor,'placement.transition.'+target.value,pid);return q
    @transactional
    def log(self,actor,i,pid,activity_date,description):
        p=self.queries.get(actor,i,pid)
        if actor!=self.students.get(p.student_id).account_id:raise PermissionError('placement_student_log_only')
        x=Placement.log_activity(p,uuid4().hex,activity_date,description,self.now());self.repo.add_log(x);self._record(actor,'placement.log.created',x.id);return x
