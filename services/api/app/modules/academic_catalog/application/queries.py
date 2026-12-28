"""Read side of academic catalog: never writes."""
from __future__ import annotations
from app.modules.academic_catalog.domain.model import *
from app.modules.academic_catalog.domain.policies import is_faculty_scoped
from app.modules.academic_catalog.application.ports import CampusAccess

class AcademicCatalogViewQueries:
 def __init__(self,repo,campus,structure:CampusAccess,source_catalog,now,audit=None):self.repo=repo;self.campus=campus;self.structure=structure;self.source=source_catalog;self.now=now;self.audit=audit
 def list(self,a,i,program_unit_id=None):
  actor=self.campus.membership(a,i)
  if not is_faculty_scoped(actor.role):return self.repo.list_curricula(i,program_unit_id)
  if program_unit_id:self.campus.assert_scope(actor,i,program_unit_id)
  allowed={unit.id for unit in self.campus.units_of(a,i)}
  return tuple(x for x in self.repo.list_curricula(i,program_unit_id) if x.program_unit_id in allowed)
 def validate(self,a,i,cid):
  actor=self.campus.membership(a,i);x=self.repo.curriculum(i,cid)
  if not x:raise ValueError('academic_catalog_not_found')
  if is_faculty_scoped(actor.role):self.campus.assert_scope(actor,i,x.program_unit_id)
  courses=self.repo.courses(cid);issues=[]
  if not courses:issues.append({'severity':'blocking','kind':'empty_curriculum'})
  seen=set()
  for c in courses:
   if c.semester<1:issues.append({'severity':'blocking','kind':'invalid_semester','course_id':c.id})
   if c.credits is not None and c.credits<0:issues.append({'severity':'blocking','kind':'negative_credits','course_id':c.id})
   if c.total_hours is not None and c.total_hours<0:issues.append({'severity':'blocking','kind':'negative_hours','course_id':c.id})
   if c.code:
    key=(c.semester,c.code.strip().upper())
    if key in seen:issues.append({'severity':'blocking','kind':'duplicate_course_code_in_semester','code':c.code,'semester':c.semester})
    seen.add(key)
   parts=[c.cmi,c.tp_td,c.tpe]
   if c.total_hours is not None and all(v is not None for v in parts) and sum(parts)!=c.total_hours:issues.append({'severity':'source_review','kind':'hour_components_mismatch','course_id':c.id,'computed':sum(parts),'declared':c.total_hours})
  return {'curriculum_id':cid,'course_count':len(courses),'blocking_count':sum(z['severity']=='blocking' for z in issues),'issues':issues,'publishable':not any(z['severity']=='blocking' for z in issues)}
 def detail(self,a,i,cid):
  actor=self.campus.membership(a,i);x=self.repo.curriculum(i,cid)
  if not x:raise ValueError('academic_catalog_not_found')
  if is_faculty_scoped(actor.role):self.campus.assert_scope(actor,i,x.program_unit_id)
  return x,self.repo.courses(cid),self.repo.prerequisites(cid)
