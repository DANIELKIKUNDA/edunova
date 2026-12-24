"""Write side of admissions_center: each command is one transaction."""
from app.shared.application.ports.unit_of_work import transactional
from dataclasses import replace
from uuid import uuid4
from app.modules.admissions_center.domain.model import *
from app.modules.applications.application.contracts import ApplicationState, DocumentState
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
  if app.state!=ApplicationState.SUBMITTED:raise ValueError('admission_application_not_submitted')
  old=self.repo.by_application(aid)
  if old:return old
  n=self.now();x=AdmissionReview(uuid4().hex,aid,i,ReviewState.PENDING,None,None,1,n,n);self.repo.save(x);self._audit(a,'admission.review.intake',x.id);self._event(a,x,'intake');return x
 @transactional
 def assign(self,a,i,rid,assignee,expected):
  self.queries.auth(a,i);x=self.repo.get(rid)
  if not x or x.institution_id!=i:raise ValueError('admission_review_not_found')
  if x.row_version!=expected:raise ValueError('admission_review_concurrent_modification')
  y=replace(x,assigned_to=assignee,state=ReviewState.IN_REVIEW if x.state==ReviewState.PENDING else x.state,row_version=x.row_version+1,updated_at=self.now());self.repo.save(y,x.row_version);self._audit(a,'admission.review.assigned',rid,{'assignee':assignee});self._event(a,y,'assigned',x.state,assignee);return y
 @transactional
 def review_document(self,a,i,rid,did,state,note=None):
  self.queries.auth(a,i);x=self.repo.get(rid)
  if not x or x.institution_id!=i:raise ValueError('admission_review_not_found')
  docs={d.id:d for d in self.apps.documents(x.application_id)}
  if did not in docs or docs[did].state!=DocumentState.UPLOADED:raise ValueError('admission_document_not_active')
  st=DocumentReviewState(state);r=DocumentReview(uuid4().hex,rid,did,st,note.strip() if note else None,a,self.now());self.repo.save_doc_review(r);self._audit(a,'admission.document.reviewed',rid,{'document_id':did,'state':st.value});return r
 @transactional
 def mark_complete(self,a,i,rid,expected):
  self.queries.auth(a,i);x=self.repo.get(rid)
  if not x or x.institution_id!=i:raise ValueError('admission_review_not_found')
  if x.row_version!=expected:raise ValueError('admission_review_concurrent_modification')
  active=[d for d in self.apps.documents(x.application_id) if d.state==DocumentState.UPLOADED];reviews={r.document_id:r for r in self.repo.doc_reviews(rid)}
  if any(d.id not in reviews or reviews[d.id].state!=DocumentReviewState.ACCEPTED for d in active):raise ValueError('admission_documents_not_all_accepted')
  y=replace(x,state=ReviewState.COMPLETE,row_version=x.row_version+1,updated_at=self.now());self.repo.save(y,x.row_version);self._audit(a,'admission.review.complete',rid);self._event(a,y,'completed',x.state);return y
 @transactional
 def request_correction(self,a,i,rid,expected,reason):
  self.queries.auth(a,i);x=self.repo.get(rid)
  if not x or x.institution_id!=i:raise ValueError('admission_review_not_found')
  if x.row_version!=expected:raise ValueError('admission_review_concurrent_modification')
  if not reason.strip():raise ValueError('admission_correction_reason_required')
  y=replace(x,state=ReviewState.CORRECTION_REQUIRED,decision_reason=reason.strip(),row_version=x.row_version+1,updated_at=self.now());self.repo.save(y,x.row_version);self.application_commands.reopen_for_correction(x.application_id);self._audit(a,'admission.correction.requested',rid);self._event(a,y,'correction_requested',x.state,reason);return y
 @transactional
 def decide(self,a,i,rid,expected,decision,reason=None):
  if ReviewState(decision)==ReviewState.ADMITTED:self.queries.ensure_capacity(rid)
  self.queries.auth(a,i,DECIDE);x=self.repo.get(rid)
  if not x or x.institution_id!=i:raise ValueError('admission_review_not_found')
  if x.row_version!=expected:raise ValueError('admission_review_concurrent_modification')
  target=ReviewState(decision)
  if target not in {ReviewState.ELIGIBLE,ReviewState.ADMITTED,ReviewState.REFUSED,ReviewState.WAITLISTED}:raise ValueError('admission_invalid_decision')
  if target in {ReviewState.ADMITTED,ReviewState.REFUSED,ReviewState.WAITLISTED} and x.state not in {ReviewState.COMPLETE,ReviewState.ELIGIBLE,ReviewState.WAITLISTED}:raise ValueError('admission_review_not_decidable')
  if target==ReviewState.REFUSED and not (reason or '').strip():raise ValueError('admission_refusal_reason_required')
  n=self.now();y=replace(x,state=target,decision_reason=reason.strip() if reason else None,row_version=x.row_version+1,updated_at=n,decided_at=n if target in {ReviewState.ADMITTED,ReviewState.REFUSED,ReviewState.WAITLISTED} else None);self.repo.save(y,x.row_version);self._audit(a,'admission.review.decided',rid,{'decision':target.value});self._event(a,y,'decision',x.state,reason);return y
 def _event(self,actor,x,event,old=None,note=None):
  self.repo.save_event(AdmissionEvent(uuid4().hex,x.id,actor,event,old.value if hasattr(old,'value') else old,x.state.value,note,self.now()))
 @transactional
 def create_committee(self,a,i,campaign_id,name,chair,members,quorum):
  self.queries.auth(a,i,DECIDE)
  if quorum<1:raise ValueError('admission_committee_invalid_quorum')
  uniq=list(dict.fromkeys([chair,*members]))
  if quorum>len(uniq):raise ValueError('admission_committee_quorum_exceeds_members')
  c=AdmissionCommittee(uuid4().hex,i,campaign_id,name.strip(),chair,quorum,True,self.now());self.repo.save_committee(c,[(x,True) for x in uniq]);return c
 @transactional
 def vote(self,a,i,cid,rid,recommendation,note=None):
  c=self.repo.committee(cid);r=self.repo.get(rid)
  if not c or c.institution_id!=i or not r or r.institution_id!=i:raise ValueError('admission_committee_or_review_not_found')
  if a not in {m.account_id for m in self.repo.committee_members(cid) if m.voting}:raise PermissionError('admission_committee_member_required')
  if self.apps.get(r.application_id).campaign_id!=c.campaign_id:raise ValueError('admission_committee_campaign_mismatch')
  if r.state not in {ReviewState.COMPLETE,ReviewState.ELIGIBLE,ReviewState.WAITLISTED}:raise ValueError('admission_review_not_votable')
  rec=recommendation.lower()
  if rec not in {'admit','refuse','waitlist','abstain'}:raise ValueError('admission_invalid_recommendation')
  v=CommitteeVote(uuid4().hex,cid,rid,a,rec,note.strip() if note else None,self.now());self.repo.save_vote(v);return v
