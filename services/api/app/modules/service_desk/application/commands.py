"""Write side of service desk: every method is one transaction."""
from uuid import uuid4
from app.modules.access_control.application.contracts import Permission as P
from app.modules.service_desk.domain.model import *
from app.modules.service_desk.domain.policies import ensure_valid_assignee,only_requester_may_apply
from app.modules.service_desk.application.ports import CampusAccess
from app.modules.service_desk.application.access import may_handle, require_staff
from app.modules.service_desk.application.queries import ServiceDeskQueries
from app.shared.application.ports.unit_of_work import transactional


class ServiceDeskCommands:
 def __init__(self,repo,queries:ServiceDeskQueries,campus:CampusAccess,students,unit_of_work,now,audit=None):
  self.repo=repo;self.queries=queries;self.campus=campus;self.students=students;self.unit_of_work=unit_of_work;self.now=now;self.audit=audit
 def _staff(self,a,i,permission):require_staff(self.queries.rights,i,a,permission)
 def _event_obj(self,x,a,t,n=None):return RequestEvent(uuid4().hex,x.id,a,t,n,self.now())
 def _audit(self,x,a,t):self.audit and self.audit.record(actor_id=a,action='service_desk.'+t,target_type='service_request',target_id=x.id,metadata={})
 @transactional
 def create(self,a,i,student_id,kind,subject,details):
  st=self.students.get(student_id)
  if not st or st.institution_id!=i or st.account_id!=a:raise PermissionError('service_request_student_scope_required')
  x=ServiceRequest.submit(uuid4().hex,i,student_id,a,kind,subject,details,self.now);e=self._event_obj(x,a,'submitted');self.repo.create_with_event(x,e);self._audit(x,a,'submitted');return x
 @transactional
 def transition(self,a,i,rid,state,expected_version,note=''):
  x=self.queries.get(a,i,rid);target=RequestState(state)
  x.ensure_version(expected_version)
  x.ensure_can_move_to(target)
  if only_requester_may_apply(target):
   if a!=x.requester_account_id:raise PermissionError('service_request_student_cancel_only')
  else:self._staff(a,i,P.REQUESTS_DECIDE)
  y=x.moved_to(target,note,self.now());t='state.'+target.value;e=self._event_obj(y,a,t,note.strip() or None);self.repo.save_with_event(y,expected_version,e);self._audit(y,a,t);return y
 @transactional
 def assign(self,a,i,rid,assignee,expected_version):
  self._staff(a,i,P.REQUESTS_ASSIGN);x=self.queries.get(a,i,rid)
  ensure_valid_assignee(may_handle(self.queries.rights,i,assignee))
  y=x.assigned(assignee,expected_version,self.now());e=self._event_obj(y,a,'assigned',assignee);self.repo.save_with_event(y,expected_version,e);self._audit(y,a,'assigned');return y
 @transactional
 def fulfill(self,a,i,rid,document_ref,sha256_hex,expected_version):
  self._staff(a,i,P.REQUESTS_FULFIL);x=self.queries.get(a,i,rid)
  y=x.fulfilled(document_ref,sha256_hex,expected_version,self.now());e=self._event_obj(y,a,'fulfilled');self.repo.save_with_event(y,expected_version,e);self._audit(y,a,'fulfilled');return y
 @transactional
 def settle(self,a,i,rid,expected_version,note):
  self._staff(a,i,P.REQUESTS_FULFIL);x=self.queries.get(a,i,rid)
  y=x.settled(note,expected_version,self.now());e=self._event_obj(y,a,'fulfilled',y.decision_reason);self.repo.save_with_event(y,expected_version,e);self._audit(y,a,'fulfilled');return y
