from __future__ import annotations
import re
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
class CampaignState(StrEnum): DRAFT='draft'; PUBLISHED='published'; CLOSED='closed'; ARCHIVED='archived'
SLUG=re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$');EMAIL=re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$');MODES={'on_campus','online','hybrid'}
EDITABLE_FIELDS=frozenset({'slug','title','summary','opens_at','closes_at','capacity','application_fee_minor','currency','contact_email','instructions','study_mode','campus_label','intake_label','eligibility_summary'})
def _ensure_identity(slug,title,summary,opens_at,closes_at,capacity,fee,currency,email,study_mode):
 if not SLUG.fullmatch(slug):raise ValueError('admissions_invalid_slug')
 if not title.strip():raise ValueError('admissions_title_required')
 if opens_at.tzinfo is None or closes_at.tzinfo is None:raise ValueError('admissions_timezone_required')
 if opens_at>=closes_at:raise ValueError('admissions_invalid_dates')
 if capacity is not None and capacity<1:raise ValueError('admissions_invalid_capacity')
 if fee<0:raise ValueError('admissions_invalid_fee')
 if len(currency)!=3 or not currency.isalpha():raise ValueError('admissions_invalid_currency')
 if email and not EMAIL.fullmatch(email):raise ValueError('admissions_invalid_contact_email')
 if study_mode not in MODES:raise ValueError('admissions_invalid_study_mode')
@dataclass(frozen=True,slots=True)
class AdmissionCampaign:
 id:str; institution_id:str; program_unit_id:str; academic_year_id:str; curriculum_id:str; slug:str; title:str; summary:str; state:CampaignState; opens_at:datetime; closes_at:datetime; capacity:int|None; application_fee_minor:int; currency:str; contact_email:str|None; row_version:int; created_by:str; created_at:datetime; published_at:datetime|None; instructions:str=''; study_mode:str='on_campus'; campus_label:str|None=None; intake_label:str|None=None; eligibility_summary:str|None=None; archived_at:datetime|None=None

 @staticmethod
 def draft(id,institution_id,*,program_unit_id,academic_year_id,curriculum_id,slug,title,summary,opens_at,closes_at,capacity,application_fee_minor,currency,contact_email,instructions,study_mode,campus_label,intake_label,eligibility_summary,created_by,now):
  """A new campaign starts as a draft with a valid identity (inputs already case-normalised by `normalised`)."""
  _ensure_identity(slug,title,summary,opens_at,closes_at,capacity,application_fee_minor,currency,contact_email,study_mode)
  return AdmissionCampaign(id,institution_id,program_unit_id,academic_year_id,curriculum_id,slug,title.strip(),summary.strip(),CampaignState.DRAFT,opens_at,closes_at,capacity,application_fee_minor,currency,contact_email,1,created_by,now,None,instructions.strip(),study_mode,campus_label.strip() if campus_label else None,intake_label.strip() if intake_label else None,eligibility_summary.strip() if eligibility_summary else None,None)
 @staticmethod
 def normalised(slug,currency,contact_email,study_mode):
  return slug.strip().lower(),currency.strip().upper(),contact_email.strip().lower() if contact_email else None,study_mode.strip().lower()
 def ensure_version(self,expected_version):
  if self.row_version!=expected_version:raise ValueError('admissions_campaign_concurrent_modification')
 def ensure_editable(self):
  if self.state!=CampaignState.DRAFT:raise ValueError('admissions_campaign_not_editable')
 def revised(self,changes):
  changes={k:v for k,v in changes.items() if k in EDITABLE_FIELDS and v is not None}
  vals={k:getattr(self,k) for k in EDITABLE_FIELDS};vals.update(changes)
  vals['slug'],vals['currency'],vals['contact_email'],vals['study_mode']=self.normalised(vals['slug'],vals['currency'],vals['contact_email'],vals['study_mode'])
  _ensure_identity(vals['slug'],vals['title'],vals['summary'],vals['opens_at'],vals['closes_at'],vals['capacity'],vals['application_fee_minor'],vals['currency'],vals['contact_email'],vals['study_mode'])
  return replace(self,**vals,row_version=self.row_version+1)
 def ensure_draft_for_publication(self):
  if self.state!=CampaignState.DRAFT:raise ValueError('admissions_campaign_not_draft')
 def closed(self):
  if self.state!=CampaignState.PUBLISHED:raise ValueError('admissions_campaign_not_published')
  return replace(self,state=CampaignState.CLOSED,row_version=self.row_version+1)
 def archived(self,now):
  if self.state not in {CampaignState.CLOSED,CampaignState.DRAFT}:raise ValueError('admissions_campaign_must_be_closed_or_draft')
  return replace(self,state=CampaignState.ARCHIVED,row_version=self.row_version+1,archived_at=now)
@dataclass(frozen=True,slots=True)
class AdmissionRequirement:
 id:str; campaign_id:str; code:str; label:str; description:str|None; required:bool; document_required:bool; ordinal:int

 @staticmethod
 def normalised_identity(code,label):
  code=code.strip().upper();label=label.strip()
  if not code or not label:raise ValueError('admissions_requirement_identity_required')
  return code,label
