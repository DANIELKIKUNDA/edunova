"""Read side of admissions_center: never writes."""
from dataclasses import replace
from uuid import uuid4
from app.modules.admissions_center.domain.model import *
from app.modules.admissions_center.domain.policies import ensure_campaign_has_room
from app.modules.applications.application.contracts import ApplicationState, DocumentState
from app.modules.campus.application.contracts import MemberRole
WRITE={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN,MemberRole.ACADEMIC_ADMIN,MemberRole.FACULTY_ADMIN}
DECIDE={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN,MemberRole.ACADEMIC_ADMIN}


class AdmissionCenterQueries:
 def __init__(self,repo,apps,campus,now,audit=None):self.repo=repo;self.apps=apps;self.campus=campus;self.now=now;self.audit=audit;self.catalog=None
 def auth(self,a,i,roles=WRITE):return self.campus.membership(a,i,roles)
 def list(self,a,i,state=None):self.auth(a,i);return self.repo.list(i,state)
 def ensure_capacity(self,rid):
  x=self.repo.get(rid)
  if not x or not self.catalog:return
  app=self.apps.get(x.application_id);campaign=self.catalog.campaign_any(app.campaign_id)
  ensure_campaign_has_room(campaign,lambda:self.repo.count_state_for_campaign(app.campaign_id,ReviewState.ADMITTED,self.apps))
 def candidate_status(self,account,aid):
  app=self.apps.get(aid)
  if not app or app.account_id!=account:raise ValueError('application_not_found')
  r=self.repo.by_application(aid);return {'application_id':aid,'status':r.state.value if r else ('submitted' if app.state==ApplicationState.SUBMITTED else app.state.value),'reason':r.decision_reason if r and r.state==ReviewState.CORRECTION_REQUIRED else None}
 def committee_tally(self,a,i,cid,rid):
  self.auth(a,i);c=self.repo.committee(cid)
  if not c or c.institution_id!=i:raise ValueError('admission_committee_not_found')
  vs=self.repo.votes(cid,rid);counts={k:0 for k in ('admit','refuse','waitlist','abstain')}
  for v in vs:counts[v.recommendation]+=1
  return {'committee_id':cid,'review_id':rid,'quorum':c.quorum,'votes_cast':len(vs),'quorum_met':len(vs)>=c.quorum,'counts':counts}
 def timeline(self,a,i,rid):
  self.auth(a,i);r=self.repo.get(rid)
  if not r or r.institution_id!=i:raise ValueError('admission_review_not_found')
  return self.repo.events(rid)
 def dashboard(self,a,i):
  self.auth(a,i);rows=self.repo.list(i);states={s.value:0 for s in ReviewState}
  for r in rows:states[r.state.value]+=1
  return {'total':len(rows),'states':states,'unassigned':sum(1 for r in rows if not r.assigned_to and r.state not in {ReviewState.ADMITTED,ReviewState.REFUSED,ReviewState.WITHDRAWN})}
