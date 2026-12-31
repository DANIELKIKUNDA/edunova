"""Write side of research: every method is one transaction."""
from uuid import uuid4
from app.modules.access_control.application.contracts import Permission as P
from app.modules.research.domain.model import *
from app.modules.research.application.ports import CampusAccess
from app.modules.research.application.access import require_right
from app.modules.research.application.queries import ResearchQueries
from app.shared.application.ports.unit_of_work import transactional

class ResearchCommands:
 def __init__(self,repo,queries:ResearchQueries,campus:CampusAccess,students,unit_of_work,now,audit=None):
  self.repo=repo;self.queries=queries;self.campus=campus;self.students=students;self.unit_of_work=unit_of_work;self.now=now;self.audit=audit
 def _may(self,a,i,permission,student):require_right(self.campus,i,a,permission,student)
 def _audit(self,a,act,id):
  if self.audit:self.audit.record(actor_id=a,action=act,target_type='research',target_id=id,metadata={})
 @transactional
 def create(self,a,i,student_id,academic_registration_id,kind,title,supervisor_account_id):
  st=self.students.get(student_id);self._may(a,i,P.RESEARCH_CREATE,st)
  ResearchProject.ensure_student_eligible(st,i)
  ResearchProject.ensure_active_registration(self.students.registrations(student_id),academic_registration_id,i)
  x=ResearchProject.propose(uuid4().hex,i,student_id,academic_registration_id,kind=kind,title=title,supervisor=self.campus.active_member(i,supervisor_account_id),supervisor_account_id=supervisor_account_id,now=self.now());self.repo.create(x);self._audit(a,'research.created',x.id);return x
 @transactional
 def transition(self,a,i,pid,state,expected_version,reason):
  x=self.queries.get(a,i,pid);self._may(a,i,P.RESEARCH_TRANSITION,self.students.get(x.student_id))
  y=x.transition(state,expected_version,reason,lambda:self.repo.revisions(pid),self.now());target=y.state;self.repo.save(y,expected_version);self._audit(a,'research.transition.'+target.value,pid);return y
 @transactional
 def submit_revision(self,a,i,pid,document_ref,sha256_hex,student_note=''):
  x=self.queries.get(a,i,pid);st=self.students.get(x.student_id)
  if a!=st.account_id:raise PermissionError('research_student_revision_only')
  r=x.submit_revision(uuid4().hex,lambda:self.repo.revisions(pid),document_ref=document_ref,sha256_hex=sha256_hex,student_note=student_note,now=self.now());self.repo.add_revision(r);self._audit(a,'research.revision.submitted',r.id);return r
 @transactional
 def review_revision(self,a,i,pid,revision_id,decision,note):
  x=self.queries.get(a,i,pid)
  if a!=x.supervisor_account_id:self._may(a,i,P.RESEARCH_REVIEW,self.students.get(x.student_id))
  rs=self.repo.revisions(pid);r=next((z for z in rs if z.id==revision_id),None)
  ResearchRevision.ensure_reviewable(r)
  q=r.review(decision,note,self.now());state=q.state;self.repo.review_revision(q);self._audit(a,'research.revision.'+state.value,r.id);return q
 @transactional
 def schedule_defense(self,a,i,pid,scheduled_at,room,chair_account_id,secretary_account_id):
  x=self.queries.get(a,i,pid);self._may(a,i,P.RESEARCH_DEFENCE,self.students.get(x.student_id))
  x.ensure_ready_for_defense();Defense.ensure_separate_roles(chair_account_id,secretary_account_id)
  for who in (chair_account_id,secretary_account_id):
   Defense.ensure_eligible_member(self.campus.active_member(i,who))
  Defense.ensure_none_scheduled(self.repo.get_defense(pid))
  d=Defense(uuid4().hex,pid,scheduled_at,room.strip(),chair_account_id,secretary_account_id,'scheduled',None,None,None,self.now());self.repo.create_defense(d);self._audit(a,'research.defense.scheduled',d.id);return d
 @transactional
 def record_defense(self,a,i,pid,decision,score,minutes_text):
  x=self.queries.get(a,i,pid);self._may(a,i,P.RESEARCH_DEFENCE_RESULT,self.students.get(x.student_id));d=self.repo.get_defense(pid)
  Defense.ensure_awaiting_result(d)
  q=d.complete(decision,score,minutes_text);self.repo.save_defense(q)
  y=x.after_defense(decision,self.now())
  if y:self.repo.save(y,x.version)
  self._audit(a,'research.defense.recorded',d.id);return q
