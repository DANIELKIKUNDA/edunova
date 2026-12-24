"""Write side of admissions_center: each command is one transaction."""
from app.shared.application.ports.unit_of_work import transactional
from uuid import uuid4
from app.modules.admissions_center.domain.model import *
from app.modules.admissions_center.domain.policies import ensure_application_can_be_taken_in, ensure_document_is_under_review
from app.modules.applications.application.contracts import DocumentState
from app.modules.campus.application.contracts import MemberRole
WRITE={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN,MemberRole.ACADEMIC_ADMIN,MemberRole.FACULTY_ADMIN}
DECIDE={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN,MemberRole.ACADEMIC_ADMIN}


class AdmissionCenterCommands:
 def __init__(self, queries, unit_of_work, repo,apps,campus,now,audit=None):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo;self.apps=apps;self.campus=campus;self.now=now;self.audit=audit;self.catalog=None
 def _audit(self,a,action,id,meta=None):
  if self.audit:self.audit.write(actor_id=a,action=action,entity_type='admission_review',entity_id=id,metadata=meta or {})
 @transactional
 def intake(self,a,i,aid):
  self.queries.auth(a,i);app=self.apps.get(aid)
  if not app or app.institution_id!=i:raise ValueError('admission_application_not_found')
  ensure_application_can_be_taken_in(app)
  old=self.repo.by_application(aid)
  if old:return old
  n=self.now();x=AdmissionReview(uuid4().hex,aid,i,ReviewState.PENDING,None,None,1,n,n);self.repo.save(x);self._audit(a,'admission.review.intake',x.id);self._event(a,x,'intake');return x
 @transactional
 def assign(self,a,i,rid,assignee,expected):
  self.queries.auth(a,i);x=self.repo.get(rid)
  if not x or x.institution_id!=i:raise ValueError('admission_review_not_found')
  x.ensure_version(expected)
  y=x.assigned(assignee,self.now());self.repo.save(y,x.row_version);self._audit(a,'admission.review.assigned',rid,{'assignee':assignee});self._event(a,y,'assigned',x.state,assignee);return y
 @transactional
 def review_document(self,a,i,rid,did,state,note=None):
  self.queries.auth(a,i);x=self.repo.get(rid)
  if not x or x.institution_id!=i:raise ValueError('admission_review_not_found')
  docs={d.id:d for d in self.apps.documents(x.application_id)}
  ensure_document_is_under_review(docs.get(did))
  st=DocumentReviewState(state);r=DocumentReview(uuid4().hex,rid,did,st,note.strip() if note else None,a,self.now());self.repo.save_doc_review(r);self._audit(a,'admission.document.reviewed',rid,{'document_id':did,'state':st.value});return r
 @transactional
 def mark_complete(self,a,i,rid,expected):
  self.queries.auth(a,i);x=self.repo.get(rid)
  if not x or x.institution_id!=i:raise ValueError('admission_review_not_found')
  x.ensure_version(expected)
  active=[d for d in self.apps.documents(x.application_id) if d.state==DocumentState.UPLOADED];reviews={r.document_id:r for r in self.repo.doc_reviews(rid)}
  y=x.completed(active,reviews,self.now());self.repo.save(y,x.row_version);self._audit(a,'admission.review.complete',rid);self._event(a,y,'completed',x.state);return y
 @transactional
 def request_correction(self,a,i,rid,expected,reason):
  self.queries.auth(a,i);x=self.repo.get(rid)
  if not x or x.institution_id!=i:raise ValueError('admission_review_not_found')
  x.ensure_version(expected)
  y=x.sent_back_for_correction(reason,self.now());self.repo.save(y,x.row_version);self.application_commands.reopen_for_correction(x.application_id);self._audit(a,'admission.correction.requested',rid);self._event(a,y,'correction_requested',x.state,reason);return y
 @transactional
 def decide(self,a,i,rid,expected,decision,reason=None):
  if ReviewState(decision)==ReviewState.ADMITTED:self.queries.ensure_capacity(rid)
  self.queries.auth(a,i,DECIDE);x=self.repo.get(rid)
  if not x or x.institution_id!=i:raise ValueError('admission_review_not_found')
  x.ensure_version(expected)
  target=ReviewState(decision)
  y=x.decided(target,reason,self.now());self.repo.save(y,x.row_version);self._audit(a,'admission.review.decided',rid,{'decision':target.value});self._event(a,y,'decision',x.state,reason);return y
 def _event(self,actor,x,event,old=None,note=None):
  self.repo.save_event(AdmissionEvent(uuid4().hex,x.id,actor,event,old.value if hasattr(old,'value') else old,x.state.value,note,self.now()))
 @transactional
 def create_committee(self,a,i,campaign_id,name,chair,members,quorum):
  self.queries.auth(a,i,DECIDE)
  c,voters=AdmissionCommittee.convene(uuid4().hex,i,campaign_id,name,chair,members,quorum,self.now());self.repo.save_committee(c,[(x,True) for x in voters]);return c
 @transactional
 def vote(self,a,i,cid,rid,recommendation,note=None):
  c=self.repo.committee(cid);r=self.repo.get(rid)
  if not c or c.institution_id!=i or not r or r.institution_id!=i:raise ValueError('admission_committee_or_review_not_found')
  if a not in {m.account_id for m in self.repo.committee_members(cid) if m.voting}:raise PermissionError('admission_committee_member_required')
  c.ensure_sits_for(self.apps.get(r.application_id).campaign_id)
  r.ensure_votable()
  v=CommitteeVote.cast(uuid4().hex,cid,rid,a,recommendation,note,self.now());self.repo.save_vote(v);return v
