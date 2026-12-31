"""Write side of teaching: each command is one transaction."""
from __future__ import annotations
from app.modules.teaching.application.policy import TeachingPolicy
from app.shared.application.ports.unit_of_work import transactional
from uuid import uuid4
from app.modules.teaching.application.ports import CampusAccess
from app.modules.teaching.domain.model import *
from app.modules.teaching.domain.policies import can_administer,can_approve_syllabus,is_limited_to_own_units,ensure_faculty_teacher_scope
from app.shared.campus_files import CAMPUS_FILE_SCHEME,content_type_for_key,file_name_for_key,key_under,safe_file_name,sniff_content_type

class TeachingCommands(TeachingPolicy):
 def __init__(self, queries, unit_of_work, repo,campus:CampusAccess,now,audit=None):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo;self.campus=campus;self.now=now;self.audit=audit
 def _audit(self,a,action,t,id,meta=None):
  if self.audit:self.audit.write(actor_id=a,action=action,entity_type=t,entity_id=id,metadata=meta or {})
 @transactional
 def create_course(self,a,i,*,code,title,description='',credits=None):
  m=self.queries.member(a,i);self.queries.writable(i)
  if not can_administer(m.role):raise PermissionError('teaching_admin_required')
  Course.ensure_code_available(self.repo.course_by_code(i,code))
  n=self.now();x=Course(uuid4().hex,i,code.strip().upper(),title.strip(),description.strip(),credits,CourseState.DRAFT,1,a,n,n);self.repo.save_course(x);self._audit(a,'teaching.course.created','teaching_course',x.id);return x
 @transactional
 def create_offering(self,a,i,*,course_id,cohort_id,academic_period_id,label):
  m=self.queries.member(a,i);self.queries.writable(i)
  if not can_administer(m.role):raise PermissionError('teaching_admin_required')
  if not self.repo.course(i,course_id):raise ValueError('teaching_course_not_found')
  c=self.campus.cohort(i,cohort_id);p=self.campus.period_exists(i,academic_period_id)
  CourseOffering.ensure_academic_scope(c,p)
  if is_limited_to_own_units(m.role) and c.program_unit_id not in self.campus.unit_subtree_ids(i,m.unit_id):raise PermissionError('teaching_scope_forbidden')
  n=self.now();x=CourseOffering(uuid4().hex,i,course_id,cohort_id,academic_period_id,label.strip(),CourseState.DRAFT,1,n,n);self.repo.save_offering(x);self._audit(a,'teaching.offering.created','teaching_offering',x.id);return x
 @transactional
 def assign_teacher(self,a,i,offering_id,*,teacher_account_id,role=TeacherRole.LEAD):
  m=self.queries.member(a,i);self.queries.writable(i)
  if not can_administer(m.role):raise PermissionError('teaching_admin_required')
  o=self.repo.offering(i,offering_id);tm=self.campus.active_member(i,teacher_account_id)
  if not o:raise ValueError('teaching_offering_not_found')
  if is_limited_to_own_units(m.role):self.queries.scope_offering(m,i,offering_id)
  TeacherAssignment.ensure_eligible_teacher(tm)
  ensure_faculty_teacher_scope(m.role,tm,lambda:self.campus.unit_subtree_ids(i,m.unit_id))
  old=self.repo.assignment(offering_id,teacher_account_id)
  if old and old.active:return old
  x=TeacherAssignment(old.id if old else uuid4().hex,i,offering_id,teacher_account_id,role,True,old.created_at if old else self.now());self.repo.save_assignment(x);self._audit(a,'teaching.teacher.assigned','teaching_assignment',x.id);return x
 @transactional
 def publish_offering(self,a,i,offering_id,expected_version):
  self.queries.teacher_for(a,i,offering_id);self.queries.writable(i);x=self.repo.offering(i,offering_id)
  if not x:raise ValueError('teaching_offering_not_found')
  y=x.publish(expected_version,self.repo.list_assignments(offering_id),self.now());self.repo.save_offering(y,x.row_version);self._audit(a,'teaching.offering.published','teaching_offering',x.id);return y
 @transactional
 def add_session(self,a,i,offering_id,*,title,starts_at,ends_at):
  self.queries.teacher_for(a,i,offering_id);self.queries.writable(i)
  off=self.repo.offering(i,offering_id)
  off.ensure_accepts_sessions()
  x=TeachingSession.plan(uuid4().hex,i,offering_id,title=title,starts_at=starts_at,ends_at=ends_at,created_by=a,now=self.now());self.repo.save_session(x);self._audit(a,'teaching.session.planned','teaching_session',x.id);return x
 @transactional
 def complete_session(self,a,i,session_id,*,summary,next_topic='',expected_version):
  x=self.repo.session(i,session_id)
  if not x:raise ValueError('teaching_session_not_found')
  self.queries.teacher_for(a,i,x.offering_id);self.queries.writable(i)
  y=x.complete(expected_version,summary,next_topic,self.now());self.repo.save_session(y,x.row_version);self._audit(a,'teaching.session.completed','teaching_session',x.id);return y
 @transactional
 def add_resource(self,a,i,offering_id,*,title,resource_type,uri,source_revision=None):
  self.queries.teacher_for(a,i,offering_id);self.queries.writable(i);off=self.repo.offering(i,offering_id)
  off.ensure_not_archived()
  n=self.now();x=CourseResource(uuid4().hex,i,offering_id,title.strip(),resource_type.strip(),uri.strip(),source_revision,ResourceState.DRAFT,1,a,n,n);self.repo.save_resource(x);self._audit(a,'teaching.resource.created','teaching_resource',x.id);return x
 @transactional
 def publish_resource(self,a,i,resource_id,expected_version):
  x=self.repo.resource(i,resource_id)
  if not x:raise ValueError('teaching_resource_not_found')
  self.queries.teacher_for(a,i,x.offering_id);self.queries.writable(i)
  y=x.publish(expected_version,self.now());self.repo.save_resource(y,x.row_version);self._audit(a,'teaching.resource.published','teaching_resource',x.id);self._announce_resource(y);return y
 @transactional
 def create_syllabus(self,a,i,offering_id,*,title,overview='',learning_outcomes=()):
  self.queries.teacher_for(a,i,offering_id);self.queries.writable(i)
  x=Syllabus.draft(uuid4().hex,i,offering_id,self.repo.list_syllabi(offering_id),title=title,overview=overview,learning_outcomes=learning_outcomes,created_by=a,now=self.now());v=x.version;self.repo.save_syllabus(x);self._audit(a,'teaching.syllabus.created','teaching_syllabus',x.id,{'version':v});return x
 @transactional
 def add_syllabus_topic(self,a,i,syllabus_id,*,title,description='',learning_objectives=(),concept_refs=(),planned_minutes=0):
  sy=self.repo.syllabus(i,syllabus_id)
  if not sy:raise ValueError('teaching_syllabus_not_found')
  self.queries.teacher_for(a,i,sy.offering_id);self.queries.writable(i)
  sy.ensure_editable()
  x=SyllabusTopic.add(uuid4().hex,sy,self.repo.list_topics(syllabus_id),title=title,description=description,learning_objectives=learning_objectives,concept_refs=concept_refs,planned_minutes=planned_minutes,now=self.now());self.repo.save_topic(x);return x
 @transactional
 def approve_syllabus(self,a,i,syllabus_id,expected_version):
  sy=self.repo.syllabus(i,syllabus_id)
  if not sy:raise ValueError('teaching_syllabus_not_found')
  m=self.queries.member(a,i);self.queries.writable(i)
  if not can_approve_syllabus(m.role,self.repo.assignment(sy.offering_id,a)):raise PermissionError('teaching_syllabus_approval_forbidden')
  self.queries.scope_offering(m,i,sy.offering_id)
  y=sy.approve(expected_version,self.repo.list_topics(syllabus_id),a,self.now())
  for previous in self.repo.list_syllabi(sy.offering_id):
   if previous.id!=sy.id and previous.is_approved:
    superseded=previous.supersede(self.now());self.repo.save_syllabus(superseded,previous.row_version)
  self.repo.save_syllabus(y,sy.row_version);self._audit(a,'teaching.syllabus.approved','teaching_syllabus',sy.id);return y
 @transactional
 def update_topic_progress(self,a,i,topic_id,*,state,expected_version):
  t=self.repo.topic(i,topic_id)
  if not t:raise ValueError('teaching_topic_not_found')
  sy=self.repo.syllabus(i,t.syllabus_id);self.queries.teacher_for(a,i,sy.offering_id);self.queries.writable(i)
  sy.ensure_approved()
  y=t.progress(state,expected_version,self.now());self.repo.save_topic(y,t.row_version);self._audit(a,'teaching.topic.progressed','teaching_topic',t.id,{'state':y.state.value});return y
 @transactional
 def revise_resource(self,a,i,resource_id,*,title,uri,source_revision=None,change_note='',expected_version):
  x=self.repo.resource(i,resource_id)
  if not x:raise ValueError('teaching_resource_not_found')
  self.queries.teacher_for(a,i,x.offering_id);self.queries.writable(i)
  x.ensure_version(expected_version)
  revs=self.repo.list_resource_revisions(resource_id);rev=ResourceRevision(uuid4().hex,i,resource_id,len(revs)+1,title.strip(),uri.strip(),source_revision,change_note.strip(),a,self.now());self.repo.save_resource_revision(rev)
  y=x.revise(title=title,uri=uri,source_revision=source_revision,now=self.now());self.repo.save_resource(y,x.row_version);self._audit(a,'teaching.resource.revised','teaching_resource',x.id,{'revision':rev.revision_no});return y
 @transactional
 def deactivate_teacher(self,a,i,offering_id,teacher_account_id):
  m=self.queries.member(a,i);self.queries.writable(i)
  if not can_administer(m.role):raise PermissionError('teaching_admin_required')
  self.queries.scope_offering(m,i,offering_id);x=self.repo.assignment(offering_id,teacher_account_id)
  if not x or not x.active:raise ValueError('teaching_assignment_not_found')
  y=x.deactivate(self.repo.list_assignments(offering_id),self.repo.offering(i,offering_id));self.repo.save_assignment(y);self._audit(a,'teaching.teacher.deactivated','teaching_assignment',x.id);return y
 @transactional
 def cancel_session(self,a,i,session_id,expected_version):
  x=self.repo.session(i,session_id)
  if not x:raise ValueError('teaching_session_not_found')
  self.queries.teacher_for(a,i,x.offering_id);self.queries.writable(i)
  y=x.cancel(expected_version,self.now());self.repo.save_session(y,x.row_version);self._audit(a,'teaching.session.cancelled','teaching_session',x.id);return y
 @transactional
 def retire_resource(self,a,i,resource_id,expected_version):
  x=self.repo.resource(i,resource_id)
  if not x:raise ValueError('teaching_resource_not_found')
  self.queries.teacher_for(a,i,x.offering_id);self.queries.writable(i)
  y=x.retire(expected_version,self.now());self.repo.save_resource(y,x.row_version);self._audit(a,'teaching.resource.retired','teaching_resource',x.id);return y
 def _announce_resource(self,x):
  if not self.notifier:return 0
  off=self.repo.offering(x.institution_id,x.offering_id)
  if not off or not off.is_published:return 0
  students=list(self.campus.cohort_student_ids(off.cohort_id))
  return self.notifier.notify(students,title=f'Nouveau document : {x.title}',body=f'{off.label} : votre enseignant a partagé un document de cours.',dedupe_key=f'teaching_resource:{x.id}:published',deep_link=f'/campus/courses/{x.institution_id}/{x.offering_id}')
 @transactional
 def upload_resource_file(self,a,i,offering_id,*,title,filename,payload,publish=False):
  if self.storage is None:raise ValueError('teaching_file_storage_unavailable')
  self.queries.teacher_for(a,i,offering_id);self.queries.writable(i);off=self.repo.offering(i,offering_id)
  off.ensure_not_archived()
  CourseResource.ensure_file_size(payload,self.FILE_MAX_BYTES)
  content_type=sniff_content_type(payload)
  CourseResource.ensure_file_type_allowed(content_type)
  safe=safe_file_name(filename,content_type)
  if self.scanner:self.scanner.scan(payload,filename=safe)
  rid=uuid4().hex;key=f'{self.queries.file_prefix(i,offering_id)}{rid}/{safe}';self.storage.put(key,payload,content_type=content_type)
  label=(title or '').strip() or safe.rsplit('.',1)[0]
  n=self.now();x=CourseResource(rid,i,offering_id,label[:240],'file',CAMPUS_FILE_SCHEME+key,None,ResourceState.DRAFT,1,a,n,n);self.repo.save_resource(x);self._audit(a,'teaching.resource.file_uploaded','teaching_resource',x.id,{'size_bytes':len(payload),'content_type':content_type})
  return self.publish_resource(a,i,rid,1) if publish else x
