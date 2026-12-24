"""Write side of the gradebook: every method is one transaction."""
from uuid import uuid4

from app.modules.campus.application.contracts import MemberRole
from app.modules.gradebook.application.access import ACADEMIC_STAFF, GradebookAccess
from app.modules.gradebook.application.ports import CampusAccess
from app.modules.gradebook.domain.model import *
from app.modules.gradebook.domain.policies import compute_result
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
 def create(self,a,i,o,*,title='Résultats académiques',pass_percent=50):
  self.access.staff(a,i,o)
  if not self.teaching.offering(i,o):raise ValueError('offering_not_found')
  if self.repo.for_offering(i,o):raise ValueError('gradebook_already_exists')
  x=Gradebook.create(uuid4().hex,i,o,title,pass_percent,a,self.now());self.repo.save_gradebook(x);self._audit(a,'gradebook.created','gradebook',x.id);return x
 @transactional
 def add_component(self,a,i,gid,*,title,kind,weight_percent,max_score,source_assignment_id=None):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid)
  if not g:raise ValueError('gradebook_not_found')
  self.access.staff(a,i,g.offering_id)
  g.ensure_structure_editable()
  c=g.new_component(uuid4().hex,self.repo.components(g.id),title=title,kind=kind,weight_percent=weight_percent,max_score=max_score,source_assignment_id=source_assignment_id,now=self.now())
  if source_assignment_id:
   ass=self.assignments.assignment(i,source_assignment_id)
   if not ass or ass.offering_id!=g.offering_id:raise ValueError('gradebook_assignment_source_mismatch')
  self.repo.save_component(c);return c
 @transactional
 def open(self,a,i,gid,expected_version):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid)
  if not g:raise ValueError('gradebook_not_found')
  self.access.staff(a,i,g.offering_id)
  y=g.open(expected_version,self.repo.components(g.id),self.now());self.repo.save_gradebook(y,g.row_version);return y
 @transactional
 def set_mark(self,a,i,gid,cid,student,*,score=None,validate=True,expected_version=None,source_ref=None,attendance='present',note=None):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid);c=self.repo.component(i,cid)
  if not g or not c or c.gradebook_id!=gid:raise ValueError('gradebook_component_not_found')
  self.access.staff(a,i,g.offering_id);self.access.student(student,i,g.offering_id)
  g.ensure_marks_writable()
  old=self.repo.mark(i,cid,student)
  x=StudentMark.record(uuid4().hex,old,c,student,score=score,attendance=attendance,note=note,validate=validate,source_ref=source_ref,author=a,now=self.now())
  self.repo.save_mark(x,expected_version if old else None);self._audit(a,'gradebook.mark.set','student_mark',x.id,{'validated':validate});return x
 @transactional
 def import_assignment_results(self,a,i,gid,cid):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid);c=self.repo.component(i,cid)
  if not g or not c or c.gradebook_id!=gid or not c.source_assignment_id:raise ValueError('gradebook_assignment_component_required')
  self.access.staff(a,i,g.offering_id);ass=self.assignments.assignment(i,c.source_assignment_id)
  if not ass or ass.state.value!='results_published':raise ValueError('gradebook_assignment_results_not_published')
  count=0
  for sub in self.assignments.submissions(ass.id):
   grade=self.assignments.grade_for_submission(sub.id)
   if not grade or grade.final_score is None:continue
   scaled=float(grade.final_score)/ass.max_score*c.max_score
   self.set_mark(a,i,g.id,c.id,sub.student_account_id,score=scaled,source_ref=f'assignment:{ass.id}:{sub.id}');count+=1
  return count
 @transactional
 def lock(self,a,i,gid,expected_version):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid)
  if not g:raise ValueError('gradebook_not_found')
  self.access.staff(a,i,g.offering_id)
  y=g.lock(expected_version,self.now());self.repo.save_gradebook(y,g.row_version);self._audit(a,'gradebook.locked','gradebook',g.id);return y
 @transactional
 def unlock_exceptionally(self,a,i,gid,expected_version,reason):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid)
  if not g:raise ValueError('gradebook_not_found')
  m=self.access.member(a,i)
  if m.role not in ACADEMIC_STAFF:raise PermissionError('gradebook_academic_admin_required')
  y=g.unlock(expected_version,reason,self.now());self.repo.save_gradebook(y,g.row_version);self._audit(a,'gradebook.unlocked_exceptionally','gradebook',g.id,{'reason':reason.strip()});return y
 @transactional
 def create_exam_session(self,a,i,gid,cid,*,kind,starts_at,ends_at,room=None,instructions=None):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid);c=self.repo.component(i,cid)
  if not g or not c or c.gradebook_id!=gid:raise ValueError('gradebook_component_not_found')
  self.access.staff(a,i,g.offering_id)
  others=self.repo.sessions_for_gradebook(i,gid) if hasattr(self.repo,'sessions_for_gradebook') else ()
  x=ExamSession.schedule(uuid4().hex,c,others,kind=kind,starts_at=starts_at,ends_at=ends_at,room=room,instructions=instructions,created_by=a,now=self.now());self.repo.save_session(x);self._audit(a,'gradebook.exam_session.scheduled','exam_session',x.id);return x
 @transactional
 def transition_exam_session(self,a,i,sid,expected_version,target,reason=None):
  x=self.repo.session(i,sid) if hasattr(self.repo,'session') else None
  if not x:raise ValueError('gradebook_exam_session_not_found')
  g=self.repo.gradebook(i,x.gradebook_id)
  if not g:raise ValueError('gradebook_not_found')
  self.access.staff(a,i,g.offering_id)
  y=x.transition(expected_version,target,reason,self.now());self.repo.save_session(y,x.row_version)
  self._audit(a,'gradebook.exam_session.'+y.state.value,'exam_session',x.id,{'reason':(reason or '').strip()})
  return y
 @transactional
 def publish(self,a,i,gid,expected_version):
  self.repo.lock_gradebook(i,gid);g=self.repo.gradebook(i,gid)
  if not g:raise ValueError('gradebook_not_found')
  self.access.staff(a,i,g.offering_id)
  g.ensure_publishable(expected_version)
  off=self.teaching.offering(i,g.offering_id);students=list(self.campus.cohort_student_ids(off.cohort_id))
  if any(not self._result(g,s).complete for s in students):raise ValueError('gradebook_incomplete_results')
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
  m=self.access.member(a,i)
  if m.role not in ACADEMIC_STAFF:raise PermissionError('gradebook_academic_admin_required')
  y=g.retract(expected_version,reason,self.now())
  # Retraction must not leave canonical StudentCourseRegistration marked VALIDATED/FAILED.
  # Until a governed reversal is available, reject this unsafe operation.
  if self.delivery:raise ValueError('gradebook_canonical_result_reversal_required')
  self.repo.save_gradebook(y,g.row_version);self._audit(a,'gradebook.results.retracted','gradebook',g.id,{'reason':reason.strip()});return y
 def _result(self,g,student):
  return compute_result(g,self.repo.components(g.id),self.repo.marks(g.id,student),student)
