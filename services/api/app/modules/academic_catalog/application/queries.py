"""Read side of academic catalog: never writes."""
from __future__ import annotations
from app.modules.access_control.application.contracts import Permission as P
from app.modules.academic_catalog.domain.policies import ensure_in_reach
from app.modules.academic_catalog.domain.model import *
from app.modules.academic_catalog.application.ports import CampusAccess

class AcademicCatalogViewQueries:
 def __init__(self,repo,campus,structure:CampusAccess,source_catalog,now,audit=None):self.repo=repo;self.campus=campus;self.structure=structure;self.source=source_catalog;self.now=now;self.audit=audit
 def list(self,a,i,program_unit_id=None):
  units=self._reach(a,i)
  if program_unit_id:ensure_in_reach(units is None or program_unit_id in units)
  return tuple(x for x in self.repo.list_curricula(i,program_unit_id) if units is None or x.program_unit_id in units)
 def _reach(self,a,i):
  """Students read the programmes they follow; staff read those of their units."""
  return None if self.campus.is_student(a,i) else self.campus.units_where(a,i,P.CURRICULA_VIEW)
 def _readable(self,a,i,x):
  units=self._reach(a,i);ensure_in_reach(units is None or x.program_unit_id in units)
 def validate(self,a,i,cid):
  x=self.repo.curriculum(i,cid)
  if not x:raise ValueError('academic_catalog_not_found')
  self._readable(a,i,x)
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
  x=self.repo.curriculum(i,cid)
  if not x:raise ValueError('academic_catalog_not_found')
  self._readable(a,i,x)
  return x,self.repo.courses(cid),self.repo.prerequisites(cid)
