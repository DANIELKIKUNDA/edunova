"""Write side of the admission campaigns."""
from __future__ import annotations
import re
from dataclasses import replace
from uuid import uuid4

from app.modules.admissions_catalog.domain.model import *
from app.modules.admissions_catalog.domain.policies import publication_issues
from app.modules.campus.application.contracts import MemberRole, PeriodType, UnitType

WRITE={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN,MemberRole.ACADEMIC_ADMIN,MemberRole.FACULTY_ADMIN}
SLUG=re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$');EMAIL=re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$');MODES={'on_campus','online','hybrid'}


class AdmissionCampaignCommands:
 def __init__(self,repo,access,academic,now,audit=None):self.repo=repo;self.access=access;self.academic=academic;self.now=now;self.audit=audit
 def _auth(self,a,i):
  m=self.access.active_member(i,a)
  if not m:raise PermissionError('campus_membership_required')
  if m.role not in WRITE:raise PermissionError('campus_role_forbidden')
 def create(self,a,i,*,program_unit_id,academic_year_id,curriculum_id,slug,title,summary,opens_at,closes_at,capacity=None,application_fee_minor=0,currency='USD',contact_email=None,instructions='',study_mode='on_campus',campus_label=None,intake_label=None,eligibility_summary=None):
  self._auth(a,i);p=self.access.unit(i,program_unit_id);y=self.access.period(i,academic_year_id);cur=self.academic.curriculum(i,curriculum_id);slug=slug.strip().lower();currency=currency.strip().upper();email=contact_email.strip().lower() if contact_email else None;study_mode=study_mode.strip().lower()
  if not self.access.is_institution_active(i):raise ValueError('admissions_institution_not_active')
  if not p or p.kind!=UnitType.PROGRAM or not p.active:raise ValueError('admissions_active_program_required')
  if not y or y.kind!=PeriodType.ACADEMIC_YEAR or not y.active:raise ValueError('admissions_active_academic_year_required')
  if not cur or cur.program_unit_id!=program_unit_id or cur.academic_year_id!=academic_year_id or not cur.published:raise ValueError('admissions_published_curriculum_required')
  self._validate_identity(slug,title,summary,opens_at,closes_at,capacity,application_fee_minor,currency,email,study_mode)
  if self.repo.slug_exists(i,slug):raise ValueError('admissions_slug_exists')
  n=self.now();x=AdmissionCampaign(uuid4().hex,i,program_unit_id,academic_year_id,curriculum_id,slug,title.strip(),summary.strip(),CampaignState.DRAFT,opens_at,closes_at,capacity,application_fee_minor,currency,email,1,a,n,None,instructions.strip(),study_mode,campus_label.strip() if campus_label else None,intake_label.strip() if intake_label else None,eligibility_summary.strip() if eligibility_summary else None,None);self.repo.save(x);self._audit(a,'admissions.campaign.created',x.id);return x
 def update_draft(self,a,i,cid,expected_version,**changes):
  self._auth(a,i);c=self.repo.campaign(i,cid)
  if not c:raise ValueError('admissions_campaign_not_found')
  if c.row_version!=expected_version:raise ValueError('admissions_campaign_concurrent_modification')
  if c.state!=CampaignState.DRAFT:raise ValueError('admissions_campaign_not_editable')
  allowed={'slug','title','summary','opens_at','closes_at','capacity','application_fee_minor','currency','contact_email','instructions','study_mode','campus_label','intake_label','eligibility_summary'};changes={k:v for k,v in changes.items() if k in allowed and v is not None}
  vals={k:getattr(c,k) for k in allowed};vals.update(changes);vals['slug']=vals['slug'].strip().lower();vals['currency']=vals['currency'].strip().upper();vals['contact_email']=vals['contact_email'].strip().lower() if vals['contact_email'] else None;vals['study_mode']=vals['study_mode'].strip().lower()
  self._validate_identity(vals['slug'],vals['title'],vals['summary'],vals['opens_at'],vals['closes_at'],vals['capacity'],vals['application_fee_minor'],vals['currency'],vals['contact_email'],vals['study_mode'])
  if vals['slug']!=c.slug and self.repo.slug_exists(i,vals['slug']):raise ValueError('admissions_slug_exists')
  x=replace(c,**vals,row_version=c.row_version+1);self.repo.save(x,c.row_version);self._audit(a,'admissions.campaign.updated',cid);return x
 def add_requirement(self,a,i,cid,*,code,label,description=None,required=True,document_required=True):
  self._auth(a,i);c=self.repo.campaign(i,cid)
  if not c:raise ValueError('admissions_campaign_not_found')
  if c.state!=CampaignState.DRAFT:raise ValueError('admissions_campaign_not_editable')
  code=code.strip().upper();label=label.strip()
  if not code or not label:raise ValueError('admissions_requirement_identity_required')
  if self.repo.requirement_by_code(cid,code):raise ValueError('admissions_requirement_code_exists')
  r=AdmissionRequirement(uuid4().hex,cid,code,label,description.strip() if description else None,required,document_required,len(self.repo.requirements(cid))+1);self.repo.add_requirement(r);self._audit(a,'admissions.requirement.added',cid,{'code':code});return r
 def remove_requirement(self,a,i,cid,rid):
  self._auth(a,i);c=self.repo.campaign(i,cid)
  if not c or c.state!=CampaignState.DRAFT:raise ValueError('admissions_campaign_not_editable')
  if not self.repo.delete_requirement(cid,rid):raise ValueError('admissions_requirement_not_found')
  self.repo.resequence_requirements(cid);self._audit(a,'admissions.requirement.removed',cid,{'requirement_id':rid})
 def publish(self,a,i,cid,expected_version):
  self._auth(a,i);c=self.repo.campaign(i,cid)
  if not c:raise ValueError('admissions_campaign_not_found')
  if c.row_version!=expected_version:raise ValueError('admissions_campaign_concurrent_modification')
  if c.state!=CampaignState.DRAFT:raise ValueError('admissions_campaign_not_draft')
  rs=self.repo.requirements(cid);cur=self.academic.curriculum(i,c.curriculum_id)
  if not rs:raise ValueError('admissions_requirements_required')
  if any(x['severity']=='blocking' for x in publication_issues(c,rs,bool(cur and cur.published))):raise ValueError('admissions_campaign_validation_failed')
  x=replace(c,state=CampaignState.PUBLISHED,row_version=c.row_version+1,published_at=self.now());self.repo.save(x,c.row_version);self._audit(a,'admissions.campaign.published',cid,{'requirements':len(rs)});return x
 def close(self,a,i,cid,expected_version):
  self._auth(a,i);c=self.repo.campaign(i,cid)
  if not c:raise ValueError('admissions_campaign_not_found')
  if c.row_version!=expected_version:raise ValueError('admissions_campaign_concurrent_modification')
  if c.state!=CampaignState.PUBLISHED:raise ValueError('admissions_campaign_not_published')
  x=replace(c,state=CampaignState.CLOSED,row_version=c.row_version+1);self.repo.save(x,c.row_version);self._audit(a,'admissions.campaign.closed',cid);return x
 def archive(self,a,i,cid,expected_version):
  self._auth(a,i);c=self.repo.campaign(i,cid)
  if not c:raise ValueError('admissions_campaign_not_found')
  if c.row_version!=expected_version:raise ValueError('admissions_campaign_concurrent_modification')
  if c.state not in {CampaignState.CLOSED,CampaignState.DRAFT}:raise ValueError('admissions_campaign_must_be_closed_or_draft')
  x=replace(c,state=CampaignState.ARCHIVED,row_version=c.row_version+1,archived_at=self.now());self.repo.save(x,c.row_version);self._audit(a,'admissions.campaign.archived',cid);return x
 def _validate_identity(self,slug,title,summary,opens_at,closes_at,capacity,fee,currency,email,study_mode):
  if not SLUG.fullmatch(slug):raise ValueError('admissions_invalid_slug')
  if not title.strip():raise ValueError('admissions_title_required')
  if opens_at.tzinfo is None or closes_at.tzinfo is None:raise ValueError('admissions_timezone_required')
  if opens_at>=closes_at:raise ValueError('admissions_invalid_dates')
  if capacity is not None and capacity<1:raise ValueError('admissions_invalid_capacity')
  if fee<0:raise ValueError('admissions_invalid_fee')
  if len(currency)!=3 or not currency.isalpha():raise ValueError('admissions_invalid_currency')
  if email and not EMAIL.fullmatch(email):raise ValueError('admissions_invalid_contact_email')
  if study_mode not in MODES:raise ValueError('admissions_invalid_study_mode')
 def _audit(self,a,action,id,meta=None):
  if self.audit:self.audit.write(actor_id=a,action=action,entity_type='admission_campaign',entity_id=id,metadata=meta or {})
