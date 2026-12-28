from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from math import isfinite

class CurriculumState(StrEnum): DRAFT='draft'; PUBLISHED='published'; RETIRED='retired'
@dataclass(frozen=True,slots=True)
class CurriculumVersion:
 id:str; institution_id:str; program_unit_id:str; code:str; title:str; version:int; state:CurriculumState; effective_academic_year_id:str; source_catalog_id:str|None; row_version:int; created_by:str; created_at:datetime; published_at:datetime|None; retired_at:datetime|None=None

 @staticmethod
 def draft(id,institution_id,program_unit_id,effective_academic_year_id,code,title,version,source_catalog_id,created_by,now,*,program,academic_year,existing):
  """A version starts as a draft of an active programme, for an active year, with a unique number."""
  if not program or program.kind!='program' or not program.active:raise ValueError('academic_catalog_active_program_required')
  if not academic_year or academic_year.kind!='academic_year' or not academic_year.active:raise ValueError('academic_catalog_active_year_required')
  if version<1:raise ValueError('academic_catalog_invalid_version')
  if not code or not title:raise ValueError('academic_catalog_identity_required')
  if any(x.version==version for x in existing):raise ValueError('academic_catalog_version_exists')
  return CurriculumVersion(id,institution_id,program_unit_id,code,title,version,CurriculumState.DRAFT,effective_academic_year_id,source_catalog_id,1,created_by,now,None,None)
 @property
 def is_published(self):return self.state==CurriculumState.PUBLISHED
 def ensure_current(self,expected_version):
  if self.row_version!=expected_version:raise ValueError('academic_catalog_concurrent_modification')
 def ensure_draft(self):
  if self.state!=CurriculumState.DRAFT:raise ValueError('academic_catalog_not_draft')
 def ensure_accepts_import(self,existing_courses):
  """A source catalogue is only imported into an empty draft."""
  self.ensure_draft()
  if existing_courses:raise ValueError('academic_catalog_already_populated')
 def publish(self,report,now):
  if not report['publishable']:raise ValueError('academic_catalog_validation_failed')
  return replace(self,state=CurriculumState.PUBLISHED,row_version=self.row_version+1,published_at=now)
 def retire(self,now):
  if not self.is_published:raise ValueError('academic_catalog_not_published')
  return replace(self,state=CurriculumState.RETIRED,row_version=self.row_version+1,retired_at=now)
@dataclass(frozen=True,slots=True)
class CurriculumCourse:
 @staticmethod
 def draft(id,curriculum_id,*,semester,ue_code,code,title,credits,total_hours,ordinal,cycle=None,level=None,existing=()):
  ue_code=ue_code.strip().upper();code=code.strip().upper();title=title.strip()
  cycle=cycle.strip() if cycle else None;level=level.strip() if level else None
  if not 1<=semester<=100:raise ValueError('academic_catalog_invalid_semester')
  if not ue_code or len(ue_code)>80 or not code or len(code)>80 or not title or len(title)>320:raise ValueError('academic_catalog_course_identity_required')
  if credits is not None and (not isfinite(credits) or credits<0):raise ValueError('academic_catalog_invalid_credits')
  if total_hours is not None and (total_hours<0 or total_hours>2147483647):raise ValueError('academic_catalog_invalid_hours')
  if any(v and len(v)>80 for v in (cycle,level)):raise ValueError('academic_catalog_invalid_course_level')
  if any(c.semester==semester and c.code and c.code.strip().upper()==code for c in existing):raise ValueError('academic_catalog_course_code_exists')
  return CurriculumCourse(id,curriculum_id,semester,ue_code,code,title,credits,total_hours,ordinal,cycle,level)

 id:str; curriculum_id:str; semester:int; ue_code:str; code:str|None; title:str; credits:float|None; total_hours:int|None; ordinal:int; cycle:str|None=None; level:str|None=None; ue_declared_credits:float|None=None; cmi:int|None=None; tp_td:int|None=None; tpe:int|None=None; percent:float|None=None
 def revise(self, *, existing, **fields):
  """Draft corrections retain identity, ordinal and source provenance."""
  validated=CurriculumCourse.draft(self.id,self.curriculum_id,ordinal=self.ordinal,
    existing=(course for course in existing if course.id!=self.id),**fields)
  return replace(self,semester=validated.semester,ue_code=validated.ue_code,code=validated.code,
    title=validated.title,credits=validated.credits,total_hours=validated.total_hours,
    cycle=validated.cycle,level=validated.level)

 def ensure_removable(self,prerequisites):
  if any(p.course_id==self.id or p.required_course_id==self.id for p in prerequisites):
   raise ValueError('academic_catalog_course_has_prerequisites')

@dataclass(frozen=True,slots=True)
class Prerequisite:
 id:str; curriculum_id:str; course_id:str; required_course_id:str; minimum_status:str
@dataclass(frozen=True,slots=True)
class CurriculumCohortBinding:
 id:str; curriculum_id:str; cohort_id:str; bound_by:str; bound_at:datetime
