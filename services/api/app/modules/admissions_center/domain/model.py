from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
class ReviewState(StrEnum): PENDING='pending'; IN_REVIEW='in_review'; CORRECTION_REQUIRED='correction_required'; COMPLETE='complete'; ELIGIBLE='eligible'; WAITLISTED='waitlisted'; ADMITTED='admitted'; REFUSED='refused'; WITHDRAWN='withdrawn'
class DocumentReviewState(StrEnum): PENDING='pending'; ACCEPTED='accepted'; REJECTED='rejected'; CORRECTION_REQUIRED='correction_required'
# A review in one of these states needs nothing more.
CLOSED_REVIEW_STATES=frozenset({ReviewState.ADMITTED,ReviewState.REFUSED,ReviewState.WITHDRAWN})
RECOMMENDATIONS=('admit','refuse','waitlist','abstain')
def is_admission(decision):
 """An admission takes a seat; an unknown decision is refused here."""
 return ReviewState(decision)==ReviewState.ADMITTED
@dataclass(frozen=True)
class AdmissionReview:
 id:str; application_id:str; institution_id:str; state:ReviewState; assigned_to:str|None; decision_reason:str|None; row_version:int; created_at:datetime; updated_at:datetime; decided_at:datetime|None=None

 def ensure_version(self,expected_version):
  if self.row_version!=expected_version:raise ValueError('admission_review_concurrent_modification')
 @property
 def is_admitted(self):return self.state==ReviewState.ADMITTED
 @property
 def requires_correction(self):return self.state==ReviewState.CORRECTION_REQUIRED
 def awaits_assignment(self):
  return not self.assigned_to and self.state not in CLOSED_REVIEW_STATES
 def _moved(self,now,**changes):
  return replace(self,row_version=self.row_version+1,updated_at=now,**changes)
 def ensure_open_for_review(self):
  if self.state in CLOSED_REVIEW_STATES:raise ValueError('admission_review_closed')
 def assigned(self,assignee,now):
  self.ensure_open_for_review()
  return self._moved(now,assigned_to=assignee,state=ReviewState.IN_REVIEW if self.state==ReviewState.PENDING else self.state)
 def ensure_documents_accepted(self,active_documents,document_reviews):
  """A file is complete only when every active document has been accepted."""
  if any(d.id not in document_reviews or document_reviews[d.id].state!=DocumentReviewState.ACCEPTED for d in active_documents):raise ValueError('admission_documents_not_all_accepted')
 def completed(self,active_documents,document_reviews,now):
  self.ensure_open_for_review();self.ensure_documents_accepted(active_documents,document_reviews)
  return self._moved(now,state=ReviewState.COMPLETE)
 def sent_back_for_correction(self,reason,now):
  self.ensure_open_for_review()
  if not reason.strip():raise ValueError('admission_correction_reason_required')
  return self._moved(now,state=ReviewState.CORRECTION_REQUIRED,decision_reason=reason.strip())
 def decided(self,target,reason,now):
  self.ensure_open_for_review()
  if target not in {ReviewState.ELIGIBLE,ReviewState.ADMITTED,ReviewState.REFUSED,ReviewState.WAITLISTED}:raise ValueError('admission_invalid_decision')
  final={ReviewState.ADMITTED,ReviewState.REFUSED,ReviewState.WAITLISTED}
  if self.state not in {ReviewState.COMPLETE,ReviewState.ELIGIBLE,ReviewState.WAITLISTED}:raise ValueError('admission_review_not_decidable')
  if target==ReviewState.REFUSED and not (reason or '').strip():raise ValueError('admission_refusal_reason_required')
  return self._moved(now,state=target,decision_reason=reason.strip() if reason else None,decided_at=now if target in final else None)
 def ensure_votable(self):
  if self.state not in {ReviewState.COMPLETE,ReviewState.ELIGIBLE,ReviewState.WAITLISTED}:raise ValueError('admission_review_not_votable')
@dataclass(frozen=True)
class DocumentReview:
 id:str; review_id:str; document_id:str; state:DocumentReviewState; note:str|None; reviewed_by:str; reviewed_at:datetime
@dataclass(frozen=True)
class AdmissionCommittee:
 id:str; institution_id:str; campaign_id:str; name:str; chair_account_id:str; quorum:int; active:bool; created_at:datetime

 @staticmethod
 def convene(id,institution_id,campaign_id,name,chair,members,quorum,now):
  """Returns the committee and its voting account ids; the chair always sits."""
  if quorum<1:raise ValueError('admission_committee_invalid_quorum')
  voters=list(dict.fromkeys([chair,*members]))
  if quorum>len(voters):raise ValueError('admission_committee_quorum_exceeds_members')
  return AdmissionCommittee(id,institution_id,campaign_id,name.strip(),chair,quorum,True,now),voters
 def ensure_sits_for(self,campaign_id):
  if campaign_id!=self.campaign_id:raise ValueError('admission_committee_campaign_mismatch')
@dataclass(frozen=True)
class CommitteeMember:
 committee_id:str; account_id:str; voting:bool
@dataclass(frozen=True)
class CommitteeVote:
 id:str; committee_id:str; review_id:str; voter_account_id:str; recommendation:str; note:str|None; voted_at:datetime

 @staticmethod
 def cast(id,committee_id,review_id,voter_account_id,recommendation,note,now):
  rec=recommendation.lower()
  if rec not in RECOMMENDATIONS:raise ValueError('admission_invalid_recommendation')
  return CommitteeVote(id,committee_id,review_id,voter_account_id,rec,note.strip() if note else None,now)
@dataclass(frozen=True)
class AdmissionEvent:
 id:str; review_id:str; actor_id:str; event_type:str; from_state:str|None; to_state:str|None; note:str|None; created_at:datetime
