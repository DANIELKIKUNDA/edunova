"""Write side of the admission campaigns."""
from __future__ import annotations
from uuid import uuid4

from app.modules.access_control.application.contracts import Permission as P, may, may_somewhere
from app.modules.admissions_catalog.domain.model import *
from app.modules.admissions_catalog.domain.policies import (ensure_campaign_prerequisites, ensure_requirement_code_is_free,
    ensure_requirements_can_be_removed, ensure_slug_is_free, published_campaign, ensure_campaign_right, ensure_campaign_scope)


class AdmissionCampaignCommands:
 def __init__(self,repo,access,academic,now,audit=None):self.repo=repo;self.access=access;self.academic=academic;self.now=now;self.audit=audit
 def _auth(self,a,i,permission):
  m=self.access.active_member(i,a)
  if not m:raise PermissionError('campus_membership_required')
  ensure_campaign_right(may_somewhere(m,permission))
  return m
 def _scope(self,m,permission,unit):ensure_campaign_scope(may(m,permission,unit))
 def create(self,a,i,*,program_unit_id,academic_year_id,curriculum_id,slug,title,summary,opens_at,closes_at,capacity=None,application_fee_minor=0,currency='USD',contact_email=None,instructions='',study_mode='on_campus',campus_label=None,intake_label=None,eligibility_summary=None):
  m=self._auth(a,i,P.CAMPAIGNS_CREATE);self._scope(m,P.CAMPAIGNS_CREATE,program_unit_id);p=self.access.unit(i,program_unit_id);y=self.access.period(i,academic_year_id);cur=self.academic.curriculum(i,curriculum_id);slug,currency,email,study_mode=AdmissionCampaign.normalised(slug,currency,contact_email,study_mode)
  ensure_campaign_prerequisites(self.access.is_institution_active(i),p,y,cur,program_unit_id,academic_year_id)
  x=AdmissionCampaign.draft(uuid4().hex,i,program_unit_id=program_unit_id,academic_year_id=academic_year_id,curriculum_id=curriculum_id,slug=slug,title=title,summary=summary,opens_at=opens_at,closes_at=closes_at,capacity=capacity,application_fee_minor=application_fee_minor,currency=currency,contact_email=email,instructions=instructions,study_mode=study_mode,campus_label=campus_label,intake_label=intake_label,eligibility_summary=eligibility_summary,created_by=a,now=self.now())
  ensure_slug_is_free(self.repo.slug_exists(i,slug))
  self.repo.save(x);self._audit(a,'admissions.campaign.created',x.id);return x
 def update_draft(self,a,i,cid,expected_version,**changes):
  m=self._auth(a,i,P.CAMPAIGNS_EDIT);c=self.repo.campaign(i,cid)
  if not c:raise ValueError('admissions_campaign_not_found')
  self._scope(m,P.CAMPAIGNS_EDIT,c.program_unit_id)
  c.ensure_version(expected_version);c.ensure_editable()
  x=c.revised(changes)
  if x.slug!=c.slug:ensure_slug_is_free(self.repo.slug_exists(i,x.slug))
  self.repo.save(x,c.row_version);self._audit(a,'admissions.campaign.updated',cid);return x
 def add_requirement(self,a,i,cid,*,code,label,description=None,required=True,document_required=True):
  m=self._auth(a,i,P.CAMPAIGNS_REQUIREMENTS);c=self.repo.campaign(i,cid)
  if not c:raise ValueError('admissions_campaign_not_found')
  self._scope(m,P.CAMPAIGNS_REQUIREMENTS,c.program_unit_id)
  c.ensure_editable()
  code,label=AdmissionRequirement.normalised_identity(code,label)
  ensure_requirement_code_is_free(self.repo.requirement_by_code(cid,code))
  r=AdmissionRequirement(uuid4().hex,cid,code,label,description.strip() if description else None,required,document_required,len(self.repo.requirements(cid))+1);self.repo.add_requirement(r);self._audit(a,'admissions.requirement.added',cid,{'code':code});return r
 def remove_requirement(self,a,i,cid,rid):
  m=self._auth(a,i,P.CAMPAIGNS_REQUIREMENTS);c=self.repo.campaign(i,cid)
  ensure_requirements_can_be_removed(c)
  self._scope(m,P.CAMPAIGNS_REQUIREMENTS,c.program_unit_id)
  if not self.repo.delete_requirement(cid,rid):raise ValueError('admissions_requirement_not_found')
  self.repo.resequence_requirements(cid);self._audit(a,'admissions.requirement.removed',cid,{'requirement_id':rid})
 def publish(self,a,i,cid,expected_version):
  m=self._auth(a,i,P.CAMPAIGNS_PUBLISH);c=self.repo.campaign(i,cid)
  if not c:raise ValueError('admissions_campaign_not_found')
  self._scope(m,P.CAMPAIGNS_PUBLISH,c.program_unit_id)
  c.ensure_version(expected_version);c.ensure_draft_for_publication()
  rs=self.repo.requirements(cid);cur=self.academic.curriculum(i,c.curriculum_id)
  x=published_campaign(c,rs,bool(cur and cur.published),self.now());self.repo.save(x,c.row_version);self._audit(a,'admissions.campaign.published',cid,{'requirements':len(rs)});return x
 def close(self,a,i,cid,expected_version):
  m=self._auth(a,i,P.CAMPAIGNS_CLOSE);c=self.repo.campaign(i,cid)
  if not c:raise ValueError('admissions_campaign_not_found')
  self._scope(m,P.CAMPAIGNS_CLOSE,c.program_unit_id)
  c.ensure_version(expected_version)
  x=c.closed();self.repo.save(x,c.row_version);self._audit(a,'admissions.campaign.closed',cid);return x
 def archive(self,a,i,cid,expected_version):
  m=self._auth(a,i,P.CAMPAIGNS_ARCHIVE);c=self.repo.campaign(i,cid)
  if not c:raise ValueError('admissions_campaign_not_found')
  self._scope(m,P.CAMPAIGNS_ARCHIVE,c.program_unit_id)
  c.ensure_version(expected_version)
  x=c.archived(self.now());self.repo.save(x,c.row_version);self._audit(a,'admissions.campaign.archived',cid);return x
 def _audit(self,a,action,id,meta=None):
  if self.audit:self.audit.write(actor_id=a,action=action,entity_type='admission_campaign',entity_id=id,metadata=meta or {})
