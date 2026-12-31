from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
class RequestKind(StrEnum): ATTESTATION='attestation'; TRANSCRIPT='transcript'; DIPLOMA='diploma'; CERTIFICATE='certificate'; DUPLICATE='duplicate'; ADMIN_CORRECTION='admin_correction'; APPEAL='appeal'; OTHER='other'
ANSWERED_KINDS=frozenset({RequestKind.ADMIN_CORRECTION,RequestKind.APPEAL,RequestKind.OTHER})
class RequestState(StrEnum): SUBMITTED='submitted'; IN_REVIEW='in_review'; ACTION_REQUIRED='action_required'; APPROVED='approved'; REJECTED='rejected'; FULFILLED='fulfilled'; CANCELLED='cancelled'
TRANSITIONS={RequestState.SUBMITTED:{RequestState.IN_REVIEW,RequestState.CANCELLED},RequestState.IN_REVIEW:{RequestState.ACTION_REQUIRED,RequestState.APPROVED,RequestState.REJECTED},RequestState.ACTION_REQUIRED:{RequestState.IN_REVIEW,RequestState.CANCELLED},RequestState.APPROVED:{RequestState.FULFILLED}}
@dataclass(frozen=True)
class ServiceRequest:
 id:str; institution_id:str; student_id:str; requester_account_id:str; kind:RequestKind; subject:str; details:str; state:RequestState; assigned_to:str|None; decision_reason:str|None; output_document_ref:str|None; output_sha256:str|None; version:int; created_at:datetime; updated_at:datetime

 @staticmethod
 def submit(id,institution_id,student_id,requester_account_id,kind,subject,details,now):
  subject=subject.strip();details=details.strip()
  if len(subject)<3 or len(subject)>200:raise ValueError('service_request_subject_invalid')
  n=now()
  return ServiceRequest(id,institution_id,student_id,requester_account_id,RequestKind(kind),subject,details,RequestState.SUBMITTED,None,None,None,None,1,n,n)
 def ensure_version(self,expected_version):
  if self.version!=expected_version:raise ValueError('service_request_concurrent_modification')
 def ensure_can_move_to(self,target):
  if target not in TRANSITIONS.get(self.state,set()):raise ValueError('service_request_invalid_transition')
 def moved_to(self,target,note,now):
  """Sending back or refusing a request requires a reason."""
  if target in {RequestState.ACTION_REQUIRED,RequestState.REJECTED} and not note.strip():raise ValueError('service_request_reason_required')
  return replace(self,state=target,decision_reason=note.strip() or self.decision_reason,version=self.version+1,updated_at=now)
 def assigned(self,assignee,expected_version,now):
  self.ensure_version(expected_version)
  return replace(self,assigned_to=assignee,version=self.version+1,updated_at=now)
 def fulfilled(self,document_ref,sha256_hex,expected_version,now):
  """Only an approved request can be closed, with a document and its fingerprint."""
  if self.state!=RequestState.APPROVED:raise ValueError('service_request_not_approved')
  if len(sha256_hex)!=64 or any(c not in '0123456789abcdefABCDEF' for c in sha256_hex):raise ValueError('service_request_sha256_invalid')
  if not document_ref.strip():raise ValueError('service_request_document_required')
  self.ensure_version(expected_version)
  return replace(self,state=RequestState.FULFILLED,output_document_ref=document_ref.strip(),output_sha256=sha256_hex.lower(),version=self.version+1,updated_at=now)
 def settled(self,note,expected_version,now):
  """A correction, an appeal or a question ends with an answer, not with a document."""
  if self.kind not in ANSWERED_KINDS:raise ValueError('service_request_document_required')
  if self.state!=RequestState.APPROVED:raise ValueError('service_request_not_approved')
  if not note.strip():raise ValueError('service_request_reason_required')
  self.ensure_version(expected_version)
  return replace(self,state=RequestState.FULFILLED,decision_reason=note.strip(),version=self.version+1,updated_at=now)
@dataclass(frozen=True)
class RequestEvent:
 id:str; request_id:str; actor_id:str; event_type:str; note:str|None; created_at:datetime
