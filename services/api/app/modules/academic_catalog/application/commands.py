"""Write side of academic catalog: each command is one transaction."""
from __future__ import annotations
from dataclasses import replace
from uuid import uuid4
from app.modules.access_control.application.contracts import Permission as P
from app.modules.academic_catalog.domain.model import *
from app.modules.academic_catalog.domain.policies import (
    ensure_accepts_prerequisite, ensure_clone_source, ensure_cohort_can_follow,
    ensure_cohort_unbound, ensure_cohort_year_compatible, ensure_prerequisite_keeps_graph_acyclic,
)
from app.modules.academic_catalog.application.ports import CampusAccess
from app.modules.academic_catalog.application.queries import AcademicCatalogViewQueries
from app.shared.application.ports.unit_of_work import transactional


class AcademicCatalogViewCommands:
 def __init__(self, queries: AcademicCatalogViewQueries, unit_of_work, repo, campus, structure: CampusAccess, source_catalog, now, audit=None):
  self.queries = queries
  self.unit_of_work = unit_of_work
  self.repo=repo;self.campus=campus;self.structure=structure;self.source=source_catalog;self.now=now;self.audit=audit
 def _auth(self,a,i,permission,cid=None,unit=None):
  """`cid`: the curriculum whose programme limits the right."""
  x=self.repo.curriculum(i,cid) if cid else None
  self.campus.allowed(a,i,permission,x.program_unit_id if x else unit);self.campus.ensure_writable(i)
 def _audit(self,a,action,id,meta=None):
  if self.audit:self.audit.write(actor_id=a,action=action,entity_type='academic_curriculum',entity_id=id,metadata=meta or {})
 @transactional
 def create(self,a,i,*,program_unit_id,effective_academic_year_id,code,title,version=1,source_catalog_id=None):
  self._auth(a,i,P.CURRICULA_CREATE,unit=program_unit_id);p=self.structure.unit(i,program_unit_id);y=self.structure.period(i,effective_academic_year_id);code=code.strip().upper();title=title.strip()
  x=CurriculumVersion.draft(uuid4().hex,i,program_unit_id,effective_academic_year_id,code,title,version,source_catalog_id,a,self.now(),program=p,academic_year=y,existing=self.repo.list_curricula(i,program_unit_id));self.repo.save_curriculum(x);self._audit(a,'academic.curriculum.created',x.id);return x
 @transactional
 def add_course(self,a,i,cid,*,semester,ue_code,code,title,credits=None,total_hours=None,cycle=None,level=None):
  self._auth(a,i,P.CURRICULA_COURSES,cid);x=self.repo.curriculum(i,cid)
  if not x:raise ValueError('academic_catalog_not_found')
  x.ensure_draft()
  existing=self.repo.courses(cid)
  ordinal=max((c.ordinal for c in existing),default=0)+1
  course=CurriculumCourse.draft(uuid4().hex,cid,semester=semester,ue_code=ue_code,code=code,title=title,credits=credits,total_hours=total_hours,ordinal=ordinal,cycle=cycle,level=level,existing=existing)
  # Lock/update version before appending rows; concurrent publish or append fails.
  self.repo.save_curriculum(replace(x,row_version=x.row_version+1),x.row_version)
  self.repo.add_courses([course]);self._audit(a,'academic.curriculum.course_added',cid,{'course_id':course.id});return course
 @transactional
 def revise_course(self,a,i,cid,course_id,*,expected_version,**fields):
  self._auth(a,i,P.CURRICULA_COURSES,cid);x=self.repo.curriculum(i,cid)
  if not x:raise ValueError('academic_catalog_not_found')
  x.ensure_current(expected_version);x.ensure_draft()
  courses={c.id:c for c in self.repo.courses(cid)}
  if course_id not in courses:raise ValueError('academic_catalog_course_not_found')
  course=courses[course_id].revise(existing=courses.values(),**fields)
  self.repo.save_curriculum(replace(x,row_version=x.row_version+1),x.row_version)
  self.repo.update_course(course)
  self._audit(a,'academic.curriculum.course_revised',cid,{'course_id':course_id})
  return course

 @transactional
 def remove_course(self,a,i,cid,course_id,*,expected_version):
  self._auth(a,i,P.CURRICULA_COURSES,cid);x=self.repo.curriculum(i,cid)
  if not x:raise ValueError('academic_catalog_not_found')
  x.ensure_current(expected_version);x.ensure_draft()
  courses={c.id:c for c in self.repo.courses(cid)}
  if course_id not in courses:raise ValueError('academic_catalog_course_not_found')
  courses[course_id].ensure_removable(self.repo.prerequisites(cid))
  self.repo.save_curriculum(replace(x,row_version=x.row_version+1),x.row_version)
  self.repo.remove_course(cid,course_id)
  self._audit(a,'academic.curriculum.course_removed',cid,{'course_id':course_id})

 @transactional
 def remove_prerequisite(self,a,i,cid,course_id,required_course_id,*,expected_version):
  self._auth(a,i,P.CURRICULA_PREREQUISITES,cid);x=self.repo.curriculum(i,cid)
  if not x:raise ValueError('academic_catalog_not_found')
  x.ensure_current(expected_version);x.ensure_draft()
  if not any(p.course_id==course_id and p.required_course_id==required_course_id
      for p in self.repo.prerequisites(cid)):
   raise ValueError('academic_catalog_prerequisite_not_found')
  self.repo.save_curriculum(replace(x,row_version=x.row_version+1),x.row_version)
  self.repo.remove_prerequisite(cid,course_id,required_course_id)
  self._audit(a,'academic.prerequisite.removed',cid,{'course_id':course_id,'required_course_id':required_course_id})

 @transactional
 def import_medicine(self,a,i,cid):
  self._auth(a,i,P.CURRICULA_IMPORT,cid);x=self.repo.curriculum(i,cid)
  if not x:raise ValueError('academic_catalog_not_found')
  x.ensure_accepts_import(self.repo.courses(cid))
  cat=self.source.catalog();rows=[];ordinal=0
  for s in cat['semesters']:
   for e in s['entries']:
    ordinal+=1;rows.append(CurriculumCourse(uuid4().hex,cid,s['semester'],e.get('ue') or 'UNSPECIFIED',e.get('code'),e.get('title') or '[SOURCE TITLE MISSING]',e.get('credits'),e.get('total_hours'),ordinal,s.get('cycle'),s.get('level'),e.get('ue_declared_credits'),e.get('cmi'),e.get('tp_td'),e.get('tpe'),e.get('percent')))
  self.repo.add_courses(rows);self._audit(a,'academic.curriculum.medicine_imported',cid,{'rows':len(rows),'source_catalog_id':cat['catalog_id']});return rows
 @transactional
 def clone_version(self,a,i,cid,*,effective_academic_year_id,version=None,code=None,title=None):
  self._auth(a,i,P.CURRICULA_CREATE,cid);src=self.repo.curriculum(i,cid)
  ensure_clone_source(src)
  existing=self.repo.list_curricula(i,src.program_unit_id);nextv=version or (max((x.version for x in existing),default=0)+1)
  dst=self.create(a,i,program_unit_id=src.program_unit_id,effective_academic_year_id=effective_academic_year_id,code=code or src.code,title=title or src.title,version=nextv,source_catalog_id=src.source_catalog_id)
  mapping={};rows=[]
  for c in self.repo.courses(cid):
   nid=uuid4().hex;mapping[c.id]=nid;rows.append(replace(c,id=nid,curriculum_id=dst.id))
  self.repo.add_courses(rows)
  for p in self.repo.prerequisites(cid):self.repo.add_prerequisite(Prerequisite(uuid4().hex,dst.id,mapping[p.course_id],mapping[p.required_course_id],p.minimum_status))
  self._audit(a,'academic.curriculum.cloned',dst.id,{'source_curriculum_id':cid,'version':nextv});return dst
 @transactional
 def add_prerequisite(self,a,i,cid,*,course_id,required_course_id,minimum_status='passed'):
  self._auth(a,i,P.CURRICULA_PREREQUISITES,cid);x=self.repo.curriculum(i,cid);minimum_status=minimum_status.strip().lower()
  ensure_accepts_prerequisite(x,minimum_status)
  courses={c.id:c for c in self.repo.courses(cid)}
  if course_id not in courses or required_course_id not in courses:raise ValueError('academic_catalog_course_not_found')
  ensure_prerequisite_keeps_graph_acyclic(courses,self.repo.prerequisites(cid),course_id,required_course_id)
  p=Prerequisite(uuid4().hex,cid,course_id,required_course_id,minimum_status)
  # Publication and content changes compete for the same aggregate revision.
  self.repo.save_curriculum(replace(x,row_version=x.row_version+1),x.row_version)
  self.repo.add_prerequisite(p);self._audit(a,'academic.prerequisite.added',cid,{'course_id':course_id,'required_course_id':required_course_id});return p
 @transactional
 def publish(self,a,i,cid,expected_version):
  self._auth(a,i,P.CURRICULA_PUBLISH,cid);x=self.repo.curriculum(i,cid)
  if not x:raise ValueError('academic_catalog_not_found')
  x.ensure_current(expected_version);x.ensure_draft()
  report=self.queries.validate(a,i,cid)
  y=x.publish(report,self.now());self.repo.save_curriculum(y,x.row_version);self._audit(a,'academic.curriculum.published',cid,{'version':x.version,'courses':report['course_count']});return y
 @transactional
 def retire(self,a,i,cid,expected_version):
  self._auth(a,i,P.CURRICULA_RETIRE,cid);x=self.repo.curriculum(i,cid)
  if not x:raise ValueError('academic_catalog_not_found')
  x.ensure_current(expected_version)
  y=x.retire(self.now());self.repo.save_curriculum(y,x.row_version);self._audit(a,'academic.curriculum.retired',cid);return y
 @transactional
 def bind_cohort(self,a,i,cid,cohort_id):
  self._auth(a,i,P.CURRICULA_COHORTS,cid);x=self.repo.curriculum(i,cid);co=self.structure.cohort(i,cohort_id)
  ensure_cohort_can_follow(x,co)
  effective=self.structure.period(i,x.effective_academic_year_id)
  period_id=co.academic_period_id;seen=set();periods=[]
  while period_id and period_id not in seen:
   seen.add(period_id);period=self.structure.period(i,period_id)
   if not period:break
   periods.append(period);period_id=period.parent_id
  ensure_cohort_year_compatible(effective,periods)
  ensure_cohort_unbound(self.repo.binding_for_cohort(i,cohort_id))
  b=CurriculumCohortBinding(uuid4().hex,cid,cohort_id,a,self.now());self.repo.add_binding(b);self._audit(a,'academic.curriculum.cohort_bound',cid,{'cohort_id':cohort_id});return b
