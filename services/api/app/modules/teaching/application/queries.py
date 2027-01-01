"""Read side of teaching: never writes."""
from __future__ import annotations
from app.modules.access_control.application.contracts import Permission as P, may, may_somewhere, units_of
from app.modules.teaching.application.policy import TeachingPolicy
from dataclasses import replace
from uuid import uuid4
from app.modules.teaching.application.ports import CampusAccess
from app.modules.teaching.domain.model import *
from app.modules.teaching.domain.policies import completion_percent,is_student,is_teacher
from app.shared.campus_files import CAMPUS_FILE_SCHEME,content_type_for_key,file_name_for_key,key_under,safe_file_name,sniff_content_type

class TeachingQueries(TeachingPolicy):
 def __init__(self,repo,campus:CampusAccess,now,audit=None):self.repo=repo;self.campus=campus;self.now=now;self.audit=audit
 def member(self,a,i):
  m=self.campus.active_member(i,a)
  if not m:raise PermissionError('teaching_membership_required')
  return m
 def writable(self,i):
  if not self.campus.is_institution_active(i):raise PermissionError('teaching_institution_not_writable')
 def _unit_of(self,i,off):
  """The programme a course is given in, looked up only when the right is limited to some units."""
  def find():
   cohort=self.campus.cohort(i,off.cohort_id);CourseOffering.ensure_academic_scope(cohort);return cohort.program_unit_id
  return find
 def teaches(self,m,o):
  ass=self.repo.assignment(o,m.account_id);return bool(is_teacher(m.role) and ass and ass.active)
 def scope_offering(self,m,i,o,permission):
  off=self.repo.offering(i,o)
  if not off:raise ValueError('teaching_offering_not_found')
  if not may(m,permission,self._unit_of(i,off)):raise PermissionError('teaching_scope_forbidden')
  return off
 def admin(self,a,i,permission):
  """An institution function, somewhere at least; the caller then checks the unit."""
  m=self.member(a,i)
  if not may_somewhere(m,permission):raise PermissionError('teaching_admin_required')
  return m
 def teacher_for(self,a,i,o,permission):
  m=self.member(a,i);off=self.repo.offering(i,o)
  if not off:raise ValueError('teaching_offering_not_found')
  if may(m,permission,self._unit_of(i,off),teaches=self.teaches(m,o)):return m
  raise PermissionError('teaching_offering_write_forbidden')
 def teaching_progress(self,a,i,offering_id):
  if offering_id not in {o.id for o in self.my_offerings(a,i)}:raise PermissionError('teaching_offering_read_forbidden')
  approved=[x for x in self.repo.list_syllabi(offering_id) if x.is_approved]
  if not approved:return {'planned_topics':0,'taught_topics':0,'completion_percent':0,'syllabus_version':None}
  sy=max(approved,key=lambda x:x.version);ts=self.repo.list_topics(sy.id);done=sum(t.is_taught for t in ts);return {'planned_topics':len(ts),'taught_topics':done,'completion_percent':completion_percent(done,len(ts)),'syllabus_version':sy.version}
 def my_offerings(self,a,i):
  m=self.member(a,i)
  if is_student(m.role):
   cohort_ids=self.campus.enrolled_cohort_ids(i,a);return tuple(o for o in self.repo.list_offerings(i) if o.cohort_id in cohort_ids and o.is_published)
  return tuple(o for o in self.repo.list_offerings(i) if self.teaches(m,o.id) or may(m,P.COURSES_VIEW_ALL,self._unit_of(i,o)))
 def offering_detail(self,a,i,offering_id):
  allowed={o.id for o in self.my_offerings(a,i)}
  if offering_id not in allowed:raise PermissionError('teaching_offering_read_forbidden')
  return {'offering':self.repo.offering(i,offering_id),'sessions':self.repo.list_sessions(offering_id),'resources':tuple(r for r in self.repo.list_resources(offering_id) if r.is_visible_to(a)),'teachers':self.repo.list_assignments(offering_id)}
 def file_prefix(self,i,offering_id):return f'teaching/{i}/{offering_id}/'
 def resource_file(self,a,i,resource_id):
  """Return (file name, content type, bytes) for someone allowed to read the course."""
  x=self.repo.resource(i,resource_id)
  if not x:raise ValueError('teaching_resource_not_found')
  if x.offering_id not in {o.id for o in self.my_offerings(a,i)}:raise PermissionError('teaching_offering_read_forbidden')
  if not x.is_visible_to(a):
   m=self.member(a,i)
   if is_student(m.role):raise PermissionError('teaching_resource_not_published')
  key=key_under(x.uri,self.file_prefix(i,x.offering_id))
  x.ensure_is_stored_file(key if self.storage is not None else None)
  return file_name_for_key(key),content_type_for_key(key),self.storage.read(key)

 def course_catalog(self,a,i):
  self.admin(a,i,P.COURSES_CATALOGUE)
  return self.repo.list_courses(i)
 def eligible_teachers(self,a,i,offering_id):
  actor=self.admin(a,i,P.COURSES_TEACHERS);units=units_of(actor,P.COURSES_TEACHERS)
  self.scope_offering(actor,i,offering_id,P.COURSES_TEACHERS)
  rows=[]
  for member in self.campus.active_members(i):
   if not is_teacher(member.role):continue
   if units is not None and member.unit_id not in units:continue
   label=self.people(i,member.account_id).get('display_name') if getattr(self,'people',None) else None
   rows.append({'account_id':member.account_id,'display_name':label})
  return rows
 def syllabi(self,a,i,offering_id):
  member=self.member(a,i)
  if offering_id not in {o.id for o in self.my_offerings(a,i)}:raise PermissionError('teaching_offering_read_forbidden')
  return [{'syllabus':s,'topics':self.repo.list_topics(s.id)}
          for s in self.repo.list_syllabi(offering_id) if not is_student(member.role) or s.is_approved]
