"""Write side of the gradebook: every method is one transaction."""
from uuid import uuid4

from app.modules.access_control.application.contracts import Permission as P
from app.modules.gradebook.application.access import GradebookAccess
from app.modules.gradebook.application.ports import CampusAccess
from app.modules.gradebook.domain.model import *
from app.modules.gradebook.domain.policies import compute_result, ensure_assignment_results_published, ensure_every_result_complete
from app.shared.application.ports.unit_of_work import transactional


class GradebookCommands:
 def __init__(self,repo,campus:CampusAccess,teaching,assignments,unit_of_work,now,audit=None,delivery=None):self.repo=repo;self.campus=campus;self.teaching=teaching;self.assignments=assignments;self.unit_of_work=unit_of_work;self.now=now;self.audit=audit;self.access=GradebookAccess(campus,teaching,delivery)
 @property
 def delivery(self):return self.access.delivery
 @delivery.setter
 def delivery(self,value):self.access.delivery=value
 def _audit(self,a,act,t,id,meta=None):
  if self.audit:self.audit.record(actor_id=a,action=act,target_type=t,target_id=id,metadata=meta or {})
 @transactional
 def create(self,a,i,o,*,title='Résultats académiques',pass_percent=DEFAULT_PASS_PERCENT):
  self.access.staff(a,i,o,P.MARKS_CREATE)
  if not self.teaching.offering(i,o):raise ValueError('offering_not_found')
  Gradebook.ensure_none_for_offering(self.repo.for_offering(i,o))
  x=Gradebook.create(uuid4().hex,i,o,title,pass_percent,a,self.now());self.repo.save_gradebook(x);self._audit(a,'gradebook.created','gradebook',x.id);return x
 @transactional
 def add_component(self,a,i,gid,*,title,kind,weight_percent,max_score,source_assignment_id=None):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid)
  if not g:raise ValueError('gradebook_not_found')
  self.access.staff(a,i,g.offering_id,P.MARKS_CREATE)
  g.ensure_structure_editable()
  c=g.new_component(uuid4().hex,self.repo.components(g.id),title=title,kind=kind,weight_percent=weight_percent,max_score=max_score,source_assignment_id=source_assignment_id,now=self.now())
  if source_assignment_id:
   GradeComponent.ensure_source_belongs_to(g,self.assignments.assignment(i,source_assignment_id))
  self.repo.save_component(c);return c
 @transactional
 def open(self,a,i,gid,expected_version):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid)
  if not g:raise ValueError('gradebook_not_found')
  self.access.staff(a,i,g.offering_id,P.MARKS_OPEN)
  y=g.open(expected_version,self.repo.components(g.id),self.now());self.repo.save_gradebook(y,g.row_version);return y
 @transactional
 def set_mark(self,a,i,gid,cid,student,*,score=None,validate=True,expected_version=None,source_ref=None,attendance='present',note=None):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid);c=self.repo.component(i,cid)
  if not g or not c or c.gradebook_id!=gid:raise ValueError('gradebook_component_not_found')
  self.access.staff(a,i,g.offering_id,P.MARKS_ENTER)
  return self._record_mark(a,i,g,c,student,score=score,validate=validate,expected_version=expected_version,source_ref=source_ref,attendance=attendance,note=note)
 def _record_mark(self,a,i,g,c,student,*,score=None,validate=True,expected_version=None,source_ref=None,attendance='present',note=None):
  self.access.student(student,i,g.offering_id)
  g.ensure_marks_writable()
  old=self.repo.mark(i,c.id,student)
  x=StudentMark.record(uuid4().hex,old,c,student,score=score,attendance=attendance,note=note,validate=validate,source_ref=source_ref,author=a,now=self.now())
  self.repo.save_mark(x,expected_version if old else None);self._audit(a,'gradebook.mark.set','student_mark',x.id,{'validated':validate});return x
 @transactional
 def record_listed(self,a,i,g,entries,source_ref):
  """Marks agreed from a list: all of them, or none."""
  self.access.staff(a,i,g.offering_id,P.MARKS_ENTER);components={c.id:c for c in self.repo.components(g.id)}
  for x in entries:self._record_mark(a,i,g,components[x.component_id],x.student_id,score=x.score,expected_version=x.version,source_ref=source_ref,attendance=x.attendance,note=x.note)
  self._audit(a,'gradebook.list.recorded','gradebook',g.id,{'marks':len(entries),'source':source_ref});return len(entries)
 @transactional
 def import_assignment_results(self,a,i,gid,cid):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid);c=self.repo.component(i,cid)
  GradeComponent.ensure_fed_by_assignment(g,c,gid)
  self.access.staff(a,i,g.offering_id,P.MARKS_IMPORT);ass=self.assignments.assignment(i,c.source_assignment_id)
  ensure_assignment_results_published(ass)
  count=0
  for sub in self.assignments.submissions(ass.id):
   grade=self.assignments.grade_for_submission(sub.id)
   if not grade or grade.final_score is None:continue
   scaled=float(grade.final_score)/ass.max_score*c.max_score
   self._record_mark(a,i,g,c,sub.student_account_id,score=scaled,source_ref=f'assignment:{ass.id}:{sub.id}');count+=1
  return count
 @transactional
 def lock(self,a,i,gid,expected_version):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid)
  if not g:raise ValueError('gradebook_not_found')
  self.access.staff(a,i,g.offering_id,P.MARKS_LOCK)
  y=g.lock(expected_version,self.now());self.repo.save_gradebook(y,g.row_version);self._audit(a,'gradebook.locked','gradebook',g.id);return y
 @transactional
 def unlock_exceptionally(self,a,i,gid,expected_version,reason):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid)
  if not g:raise ValueError('gradebook_not_found')
  self.access.supervisor(a,i,g.offering_id,P.MARKS_UNLOCK)
  y=g.unlock(expected_version,reason,self.now());self.repo.save_gradebook(y,g.row_version);self._audit(a,'gradebook.unlocked_exceptionally','gradebook',g.id,{'reason':reason.strip()});return y
 @transactional
 def create_exam_session(self,a,i,gid,cid,*,kind,starts_at,ends_at,room=None,instructions=None):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid);c=self.repo.component(i,cid)
  if not g or not c or c.gradebook_id!=gid:raise ValueError('gradebook_component_not_found')
  self.access.staff(a,i,g.offering_id,P.MARKS_EXAMS)
  others=self.repo.sessions_for_gradebook(i,gid) if hasattr(self.repo,'sessions_for_gradebook') else ()
  x=ExamSession.schedule(uuid4().hex,c,others,kind=kind,starts_at=starts_at,ends_at=ends_at,room=room,instructions=instructions,created_by=a,now=self.now());self.repo.save_session(x);self._audit(a,'gradebook.exam_session.scheduled','exam_session',x.id);return x
 @transactional
 def transition_exam_session(self,a,i,sid,expected_version,target,reason=None):
  x=self.repo.session(i,sid) if hasattr(self.repo,'session') else None
  if not x:raise ValueError('gradebook_exam_session_not_found')
  g=self.repo.gradebook(i,x.gradebook_id)
  if not g:raise ValueError('gradebook_not_found')
  self.access.staff(a,i,g.offering_id,P.MARKS_EXAMS)
  y=x.transition(expected_version,target,reason,self.now());self.repo.save_session(y,x.row_version)
  self._audit(a,'gradebook.exam_session.'+y.state.value,'exam_session',x.id,{'reason':(reason or '').strip()})
  return y
 @transactional
 def publish(self,a,i,gid,expected_version):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid)
  if not g:raise ValueError('gradebook_not_found')
  self.access.staff(a,i,g.offering_id,P.MARKS_PUBLISH)
  g.ensure_publishable(expected_version)
  off=self.teaching.offering(i,g.offering_id);students=list(self.campus.cohort_student_ids(off.cohort_id))
  ensure_every_result_complete(self._result(g,s) for s in students)
  # Preflight all canonical course registrations before changing the publication state.
  # Otherwise a late eligibility failure can leave a published gradebook with partial student updates.
  if self.delivery:
   for student in students:self.delivery.assert_student_eligible(student,i,g.offering_id)
  y=g.publish(self.now());self.repo.save_gradebook(y,g.row_version)
  if self.delivery:
   for student in students:
    r=self._result(y,student);self.delivery.record_published_result(a,i,g.offering_id,student,passed=r.passed,complete=r.complete,published=True,gradebook_id=g.id,percent=r.percent,components=r.components)
  self._audit(a,'gradebook.results.published','gradebook',g.id,{'students':len(students)});return y
 @transactional
 def retract(self,a,i,gid,expected_version,reason):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid)
  if not g:raise ValueError('gradebook_not_found')
  self.access.supervisor(a,i,g.offering_id,P.MARKS_RETRACT)
  y=g.retract(expected_version,reason,self.now(),canonical_results_recorded=bool(self.delivery))
  self.repo.save_gradebook(y,g.row_version);self._audit(a,'gradebook.results.retracted','gradebook',g.id,{'reason':reason.strip()});return y
 def _result(self,g,student):
  return compute_result(g,self.repo.components(g.id),self.repo.marks(g.id,student),student)
