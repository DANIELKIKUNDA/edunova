"""Read side of admissions_center: never writes."""
from dataclasses import replace
from uuid import uuid4
from app.modules.access_control.application.contracts import Permission as P
from app.modules.admissions_center.domain.model import *
from app.modules.admissions_center.domain.policies import ensure_campaign_has_room,candidate_visible_status

class AdmissionCenterQueries:
 def __init__(self,repo,apps,campus,now,audit=None):self.repo=repo;self.apps=apps;self.campus=campus;self.now=now;self.audit=audit;self.catalog=None;self.people=None
 def reach(self,a,i,permission=P.ADMISSIONS_VIEW):
  """The units where the actor may do this: None without limit. Refused when nowhere."""
  return self.campus.units_where(a,i,permission)
 def _covers(self,units,i,campaign):return units is None or bool(campaign and campaign.program_unit_id in units)
 def assert_application_scope(self,units,i,application):
  if not application or application.institution_id!=i:raise ValueError('admission_application_not_found')
  if units is None:return
  if not self._covers(units,i,self.catalog.campaign(i,application.campaign_id) if self.catalog else None):raise PermissionError('campus_scope_forbidden')
 def authorised_review(self,actor,i,rid):
  review=self.repo.get(rid)
  if not review or review.institution_id!=i:raise ValueError('admission_review_not_found')
  self.assert_application_scope(actor,i,self.apps.get(review.application_id))
  return review
 def list(self,a,i,state=None):
  units=self.reach(a,i)
  rows=self.repo.list(i,state)
  if units is None:return rows
  campaign_ids={c.id for c in self.catalog.list(i) if c.program_unit_id in units} if self.catalog else set()
  return tuple(r for r in rows if (app:=self.apps.get(r.application_id)) and app.campaign_id in campaign_ids)
 def queue(self,a,i):
  allowed=self.reach(a,i)
  campaigns={c.id:c for c in self.catalog.list(i)} if self.catalog else {}
  result=[]
  for application in self.apps.submitted_for_institution(i):
   campaign=campaigns.get(application.campaign_id)
   if not campaign or (allowed is not None and campaign.program_unit_id not in allowed):continue
   review=self.repo.by_application(application.id)
   result.append({'application':application,'campaign':campaign,'review':review})
  return tuple(result)
 def detail(self,a,i,rid):
  actor=self.reach(a,i);review=self.authorised_review(actor,i,rid)
  application=self.apps.get(review.application_id)
  campaign=self.catalog.campaign(i,application.campaign_id)
  # Reopened drafts are private until the candidate resubmits.
  return {'review':review,'application':application if application.is_submitted else None,
          'campaign':campaign,'documents':tuple(d for d in self.apps.documents(application.id) if d.is_uploaded) if application.is_submitted else (),
          'document_reviews':self.repo.doc_reviews(rid) if application.is_submitted else ()}
 def document_content(self,a,i,rid,did):
  actor=self.reach(a,i,P.ADMISSIONS_DOCUMENTS_OPEN);review=self.authorised_review(actor,i,rid)
  return self.apps.review_document_content(review.application_id,did)
 def ensure_capacity(self,x):
  """`x` is a review the caller has already authorised for its institution."""
  if not self.catalog:return
  app=self.apps.get(x.application_id);campaign=self.catalog.campaign_any(app.campaign_id)
  ensure_campaign_has_room(campaign,lambda:self.repo.count_state_for_campaign(app.campaign_id,ReviewState.ADMITTED,self.apps))
 def is_application_final(self,aid):
  review=self.repo.by_application(aid)
  return review is not None and review.state in CLOSED_REVIEW_STATES
 def candidate_status(self,account,aid):
  app=self.apps.get(aid)
  if not app or app.account_id!=account:raise ValueError('application_not_found')
  r=self.repo.by_application(aid);status,reason=candidate_visible_status(app,r);return {'application_id':aid,'status':status,'reason':reason}
 def eligible_members(self,a,i,campaign_id,committee=False):
  units=self.reach(a,i,P.ADMISSIONS_COMMITTEE if committee else P.ADMISSIONS_ASSIGN)
  campaign=self.catalog.campaign(i,campaign_id)
  if not campaign:raise ValueError('admission_campaign_not_found')
  if not self._covers(units,i,campaign):raise PermissionError('campus_scope_forbidden')
  needed=P.ADMISSIONS_VOTE if committee else P.ADMISSIONS_VIEW
  result=[]
  for member in self.campus.colleagues_who_may(i,needed,campaign.program_unit_id):
   label=self.people(i,member.account_id).get('display_name') if self.people else None
   result.append({'account_id':member.account_id,'role':member.role.value,'display_name':label})
  return result
 def committee_work(self,a,i):
  oversees=self.campus.may_somewhere(a,i,P.ADMISSIONS_COMMITTEE);units=self.reach(a,i,P.ADMISSIONS_COMMITTEE if oversees else P.ADMISSIONS_VOTE);result=[]
  for c in self.repo.committees(i):
   campaign=self.catalog.campaign(i,c.campaign_id)
   if not campaign:continue
   if not self._covers(units,i,campaign):continue
   members=self.repo.committee_members(c.id)
   voting=a in {m.account_id for m in members if m.voting}
   if not voting and not oversees:continue
   cases=[]
   for r in self.repo.list(i):
    app=self.apps.get(r.application_id)
    if app and app.is_submitted and app.campaign_id==c.campaign_id:
     cases.append({'review_id':r.id,'given_names':app.given_names,'family_name':app.family_name,'state':r.state.value})
   result.append({'id':c.id,'name':c.name,'campaign_id':c.campaign_id,'campaign_title':campaign.title,
     'chair_account_id':c.chair_account_id,'quorum':c.quorum,'active':c.active,'can_vote':voting,'cases':cases})
  return result
 def committee_tally(self,a,i,cid,rid):
  oversees=self.campus.may_somewhere(a,i,P.ADMISSIONS_COMMITTEE);actor=self.reach(a,i,P.ADMISSIONS_COMMITTEE if oversees else P.ADMISSIONS_VOTE);c=self.repo.committee(cid)
  if not c or c.institution_id!=i:raise ValueError('admission_committee_not_found')
  if not oversees and a not in {m.account_id for m in self.repo.committee_members(cid) if m.voting}:raise PermissionError('admission_committee_member_required')
  review=self.authorised_review(actor,i,rid)
  c.ensure_sits_for(self.apps.get(review.application_id).campaign_id)
  vs=self.repo.votes(cid,rid);counts={k:0 for k in RECOMMENDATIONS}
  for v in vs:counts[v.recommendation]+=1
  return {'committee_id':cid,'review_id':rid,'quorum':c.quorum,'votes_cast':len(vs),'quorum_met':len(vs)>=c.quorum,'counts':counts}
 def timeline(self,a,i,rid):
  actor=self.reach(a,i);self.authorised_review(actor,i,rid)
  return self.repo.events(rid)
 def dashboard(self,a,i):
  self.reach(a,i,P.ADMISSIONS_DASHBOARD);rows=self.list(a,i);states={s.value:0 for s in ReviewState}
  for r in rows:states[r.state.value]+=1
  return {'total':len(rows),'states':states,'unassigned':sum(1 for r in rows if r.awaits_assignment())}
