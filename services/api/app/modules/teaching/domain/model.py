from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

class CourseState(StrEnum): DRAFT='draft'; PUBLISHED='published'; ARCHIVED='archived'
class SessionState(StrEnum): PLANNED='planned'; COMPLETED='completed'; CANCELLED='cancelled'
class ResourceState(StrEnum): DRAFT='draft'; PUBLISHED='published'; RETIRED='retired'
class TeacherRole(StrEnum): LEAD='lead'; CO_TEACHER='co_teacher'; ASSISTANT='assistant'
class SyllabusState(StrEnum): DRAFT='draft'; APPROVED='approved'; SUPERSEDED='superseded'
class TopicState(StrEnum): PLANNED='planned'; IN_PROGRESS='in_progress'; TAUGHT='taught'; SKIPPED='skipped'

@dataclass(frozen=True,slots=True)
class Course:
 id:str; institution_id:str; code:str; title:str; description:str; credits:int|None; state:CourseState; row_version:int; created_by:str; created_at:datetime; updated_at:datetime

 @staticmethod
 def ensure_code_available(course_with_same_code):
  if course_with_same_code:raise ValueError('teaching_course_code_exists')
@dataclass(frozen=True,slots=True)
class CourseOffering:
 id:str; institution_id:str; course_id:str; cohort_id:str; academic_period_id:str; label:str; state:CourseState; row_version:int; created_at:datetime; updated_at:datetime

 @staticmethod
 def ensure_academic_scope(cohort,period_known=True):
  """An offering is anchored to an existing cohort and academic period."""
  if not cohort or not period_known:raise ValueError('teaching_invalid_academic_scope')
 @property
 def is_published(self):return self.state==CourseState.PUBLISHED
 def ensure_version(self,expected_version):
  if self.row_version!=expected_version:raise ValueError('teaching_concurrent_modification')
 def publish(self,expected_version,assignments,now):
  self.ensure_version(expected_version)
  if not assignments:raise ValueError('teaching_teacher_required_before_publish')
  self.ensure_not_archived()
  return replace(self,state=CourseState.PUBLISHED,row_version=self.row_version+1,updated_at=now)
 def ensure_not_archived(self):
  if self.state==CourseState.ARCHIVED:raise ValueError('teaching_offering_archived')
 def ensure_accepts_sessions(self):
  if self.state!=CourseState.PUBLISHED:raise ValueError('teaching_offering_not_published')
@dataclass(frozen=True,slots=True)
class TeacherAssignment:
 id:str; institution_id:str; offering_id:str; teacher_account_id:str; role:TeacherRole; active:bool; created_at:datetime

 @staticmethod
 def ensure_eligible_teacher(member):
  """Only an active member holding the teacher role may teach a course."""
  if not member or member.role!='teacher':raise ValueError('teaching_active_teacher_required')
 @property
 def is_lead(self):return self.role==TeacherRole.LEAD
 def deactivate(self,assignments,offering):
  """A published offering never loses its last lead teacher."""
  if self.is_lead and len([z for z in assignments if z.role==TeacherRole.LEAD])<=1 and offering.state==CourseState.PUBLISHED:raise ValueError('teaching_lead_required')
  return replace(self,active=False)
@dataclass(frozen=True,slots=True)
class TeachingSession:
 id:str; institution_id:str; offering_id:str; title:str; starts_at:datetime; ends_at:datetime; state:SessionState; summary:str; next_topic:str; row_version:int; created_by:str; created_at:datetime; updated_at:datetime

 @staticmethod
 def plan(id,institution_id,offering_id,*,title,starts_at,ends_at,created_by,now):
  if starts_at>=ends_at:raise ValueError('teaching_invalid_session_time')
  return TeachingSession(id,institution_id,offering_id,title.strip(),starts_at,ends_at,SessionState.PLANNED,'','',1,created_by,now,now)
 def ensure_version(self,expected_version):
  if self.row_version!=expected_version:raise ValueError('teaching_concurrent_modification')
 def complete(self,expected_version,summary,next_topic,now):
  self.ensure_version(expected_version)
  if self.state!=SessionState.PLANNED:raise ValueError('teaching_session_not_planned')
  if not summary.strip():raise ValueError('teaching_session_summary_required')
  return replace(self,state=SessionState.COMPLETED,summary=summary.strip(),next_topic=next_topic.strip(),row_version=self.row_version+1,updated_at=now)
 def cancel(self,expected_version,now):
  self.ensure_version(expected_version)
  if self.state==SessionState.COMPLETED:raise ValueError('teaching_completed_session_immutable')
  if self.state!=SessionState.PLANNED:raise ValueError('teaching_session_not_planned')
  return replace(self,state=SessionState.CANCELLED,row_version=self.row_version+1,updated_at=now)
@dataclass(frozen=True,slots=True)
class CourseResource:
 id:str; institution_id:str; offering_id:str; title:str; resource_type:str; uri:str; source_revision:str|None; state:ResourceState; row_version:int; created_by:str; created_at:datetime; updated_at:datetime

 @staticmethod
 def ensure_file_size(payload,max_bytes):
  if not payload or len(payload)>max_bytes:raise ValueError('teaching_file_size_invalid')
 @staticmethod
 def ensure_file_type_allowed(content_type):
  if not content_type:raise ValueError('teaching_file_type_not_allowed')
 def ensure_is_stored_file(self,storage_key):
  """Only a resource kept in our own storage can be downloaded."""
  if not storage_key:raise ValueError('teaching_resource_not_a_file')
 def ensure_version(self,expected_version):
  if self.row_version!=expected_version:raise ValueError('teaching_concurrent_modification')
 @property
 def is_published(self):return self.state==ResourceState.PUBLISHED
 def is_visible_to(self,account_id):
  """Until it is published, a resource is only shown to whoever created it."""
  return self.is_published or self.created_by==account_id
 def publish(self,expected_version,now):
  self.ensure_version(expected_version)
  return replace(self,state=ResourceState.PUBLISHED,row_version=self.row_version+1,updated_at=now)
 def revise(self,*,title,uri,source_revision,now):
  """A new content goes back to draft until it is published again."""
  return replace(self,title=title.strip(),uri=uri.strip(),source_revision=source_revision,state=ResourceState.DRAFT,row_version=self.row_version+1,updated_at=now)
 def retire(self,expected_version,now):
  self.ensure_version(expected_version)
  return replace(self,state=ResourceState.RETIRED,row_version=self.row_version+1,updated_at=now)

@dataclass(frozen=True,slots=True)
class Syllabus:
 id:str; institution_id:str; offering_id:str; version:int; title:str; overview:str; learning_outcomes:tuple[str,...]; state:SyllabusState; row_version:int; created_by:str; approved_by:str|None; created_at:datetime; updated_at:datetime

 @staticmethod
 def draft(id,institution_id,offering_id,existing,*,title,overview,learning_outcomes,created_by,now):
  if not title.strip():raise ValueError('teaching_syllabus_title_required')
  version=max((x.version for x in existing),default=0)+1
  return Syllabus(id,institution_id,offering_id,version,title.strip(),overview.strip(),tuple(x.strip() for x in learning_outcomes if x.strip()),SyllabusState.DRAFT,1,created_by,None,now,now)
 @property
 def is_approved(self):return self.state==SyllabusState.APPROVED
 def ensure_editable(self):
  if self.state!=SyllabusState.DRAFT:raise ValueError('teaching_syllabus_locked')
 def ensure_approved(self):
  if self.state!=SyllabusState.APPROVED:raise ValueError('teaching_syllabus_not_approved')
 def approve(self,expected_version,topics,approved_by,now):
  if self.row_version!=expected_version:raise ValueError('teaching_concurrent_modification')
  if not topics:raise ValueError('teaching_syllabus_topic_required')
  return replace(self,state=SyllabusState.APPROVED,row_version=self.row_version+1,approved_by=approved_by,updated_at=now)
 def supersede(self,now):
  return replace(self,state=SyllabusState.SUPERSEDED,row_version=self.row_version+1,updated_at=now)
@dataclass(frozen=True,slots=True)
class SyllabusTopic:
 id:str; institution_id:str; syllabus_id:str; position:int; title:str; description:str; learning_objectives:tuple[str,...]; concept_refs:tuple[str,...]; planned_minutes:int; state:TopicState; row_version:int; updated_at:datetime

 @staticmethod
 def add(id,syllabus,existing,*,title,description,learning_objectives,concept_refs,planned_minutes,now):
  if not title.strip() or planned_minutes<0:raise ValueError('teaching_invalid_topic')
  return SyllabusTopic(id,syllabus.institution_id,syllabus.id,len(existing)+1,title.strip(),description.strip(),tuple(z.strip() for z in learning_objectives if z.strip()),tuple(z.strip() for z in concept_refs if z.strip()),planned_minutes,TopicState.PLANNED,1,now)
 @property
 def is_taught(self):return self.state==TopicState.TAUGHT
 def progress(self,state,expected_version,now):
  if self.row_version!=expected_version:raise ValueError('teaching_concurrent_modification')
  return replace(self,state=TopicState(state),row_version=self.row_version+1,updated_at=now)
@dataclass(frozen=True,slots=True)
class ResourceRevision:
 id:str; institution_id:str; resource_id:str; revision_no:int; title:str; uri:str; source_revision:str|None; change_note:str; created_by:str; created_at:datetime
