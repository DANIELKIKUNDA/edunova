"""Read side of service desk: never writes."""
from dataclasses import replace
from app.modules.access_control.application.contracts import Permission as P
from app.modules.service_desk.domain.model import *
from app.modules.service_desk.domain.policies import ensure_valid_queue_page
from app.modules.service_desk.application.ports import CampusAccess
from app.modules.access_control.application.ports import AccessRights
from app.modules.service_desk.application.access import require_staff


class ServiceDeskQueries:
 def __init__(self,repo,campus:CampusAccess,students,rights:AccessRights):
  self.rights=rights;self.repo=repo;self.campus=campus;self.students=students
 def _staff(self,a,i,permission=P.REQUESTS_VIEW):require_staff(self.rights,i,a,permission)
 def get(self,a,i,rid):
  x=self.repo.get(i,rid)
  if not x:raise ValueError('service_request_not_found')
  if a!=x.requester_account_id:self._staff(a,i)
  return x
 def mine(self,a,i,student_id):
  st=self.students.get(student_id)
  if not st or st.institution_id!=i or st.account_id!=a:raise PermissionError('service_request_student_scope_required')
  return self.repo.list_student(i,student_id)
 def queue(self,a,i,state=None,assigned_to=None,limit=100,offset=0):
  self._staff(a,i)
  if state is not None:state=RequestState(state).value
  ensure_valid_queue_page(limit,offset)
  return self.repo.list_queue(i,state,assigned_to,limit,offset)
 def dashboard(self,a,i):
  self._staff(a,i,P.REQUESTS_DASHBOARD)
  return self.repo.status_counts(i)
 def timeline(self,a,i,rid):
  x=self.get(a,i,rid)
  events=self.repo.events(x.id)
  # Internal assignment notes and staff-only metadata must not leak into student self-service.
  if a==x.requester_account_id:
   return [replace(e,note=None) if e.event_type=='assigned' else e for e in events]
  return events
