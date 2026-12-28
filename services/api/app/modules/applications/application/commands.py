"""Write side of applications: each command is one transaction."""
from app.modules.applications.application.policy import ApplicationPolicy
from app.shared.application.ports.unit_of_work import transactional
from hashlib import sha256
import json,re
from uuid import uuid4
from pathlib import PurePath
from app.modules.applications.domain.model import *
from app.modules.applications.domain.policies import (ensure_campaign_is_open, ensure_can_be_reopened, ensure_content_matches_declared_type,
    ensure_document_is_expected, ensure_document_size_is_allowed, ensure_document_type_is_allowed, ensure_dossier_complete, ensure_required_consents, ensure_application_withdrawable_after_review)


class ApplicationCommands(ApplicationPolicy):
 admission_final = None  # wired to the admission read port by the composition root
 def __init__(self, queries, unit_of_work, repo,catalog_repo,campus_repo,storage,now,audit=None,scanner=None):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo;self.catalog_repo=catalog_repo;self.campus_repo=campus_repo;self.storage=storage;self.now=now;self.audit=audit;self.scanner=scanner
 def _audit(self,a,action,x,meta=None):
  if self.audit:self.audit.write(actor_id=a,action=action,entity_type='candidate_application',entity_id=x,metadata=meta or {})
 @transactional
 def create(self,account,campaign_id,**profile):
  c=self.catalog_repo.campaign_any(campaign_id)
  if not c:raise ValueError('application_campaign_not_found')
  n=self.now()
  ensure_campaign_is_open(c,n)
  old=self.repo.by_account_campaign(account,campaign_id)
  if old:return old
  x=CandidateApplication.start(uuid4().hex,account,c,profile,n)
  self.repo.save(x);self._audit(account,'application.created',x.id);return x
 @transactional
 def update(self,account,aid,expected_version,**changes):
  x=self.queries.owned(account,aid,lock=True)
  x.ensure_editable();x.ensure_version(expected_version)
  y=x.revised(changes,self.now())
  self.repo.save(y,x.row_version);self._audit(account,'application.updated',aid);return y
 @transactional
 def upload(self,account,aid,requirement_code,filename,content_type,payload):
  x=self.queries.owned(account,aid,lock=True)
  x.ensure_editable()
  rs={r.code:r for r in self.catalog_repo.requirements(x.campaign_id)}
  ensure_document_is_expected(rs,requirement_code)
  ensure_document_type_is_allowed(content_type)
  ensure_document_size_is_allowed(payload)
  ensure_content_matches_declared_type(content_type,payload)
  safe=PurePath(filename).name[:180] or 'document';digest=sha256(payload).hexdigest()
  for z in self.repo.documents(x.id):
   if z.requirement_code==requirement_code and z.sha256==digest and z.is_uploaded:return z
  if self.scanner:self.scanner.scan(payload,filename=safe)
  did=uuid4().hex;key=f'applications/{x.institution_id}/{x.id}/{did}-{safe}'
  self.storage.put(key,payload,content_type=content_type)
  d=ApplicationDocument(did,x.id,requirement_code,safe,content_type,len(payload),digest,key,DocumentState.UPLOADED,self.now())
  current=[z for z in self.repo.documents(x.id) if z.requirement_code==requirement_code and z.is_uploaded]
  self.repo.add_document(d)
  for z in current:self.repo.mark_replaced(z.id,d.id)
  self._audit(account,'application.document.uploaded',aid,{'requirement_code':requirement_code,'sha256':digest,'size_bytes':len(payload)});return d
 @transactional
 def accept_consent(self,account,aid,kind,policy_version,evidence):
  x=self.queries.owned(account,aid,lock=True)
  x.ensure_editable()
  c=ApplicationConsent.accept(uuid4().hex,aid,kind,policy_version,evidence,self.now());self.repo.add_consent(c);self._audit(account,'application.consent.accepted',aid,{'kind':c.kind.value,'policy_version':c.policy_version});return c
 @transactional
 def delete_document(self,account,aid,did):
  x=self.queries.owned(account,aid,lock=True)
  x.ensure_editable()
  d=next((z for z in self.repo.documents(aid) if z.id==did and z.is_uploaded),None)
  if not d:raise ValueError('application_document_not_found')
  self.repo.delete_document(did);self.storage.delete(d.storage_key);self._audit(account,'application.document.deleted',aid,{'document_id':did})
 @transactional
 def reopen_for_correction(self,aid):
  x=self.repo.get_for_update(aid)
  ensure_can_be_reopened(x)
  y=x.reopened(self.now());self.repo.save(y,x.row_version);return y
 @transactional
 def withdraw(self,account,aid,expected_version):
  x=self.queries.owned(account,aid,lock=True)
  if self.admission_final is not None:ensure_application_withdrawable_after_review(self.admission_final(aid))
  x.ensure_version(expected_version)
  y=x.withdrawn(self.now());self.repo.save(y,x.row_version);self._audit(account,'application.withdrawn',aid);return y
 @transactional
 def submit(self,account,aid,expected_version):
  x=self.queries.owned(account,aid,lock=True)
  x.ensure_still_draft();x.ensure_version(expected_version)
  c=self.catalog_repo.campaign(x.institution_id,x.campaign_id);n=self.now()
  ensure_campaign_is_open(c,n)
  ensure_dossier_complete(self.queries.readiness(account,aid)['ready'])
  ensure_required_consents({z.kind for z in self.repo.consents(aid)})
  docs=sorted((d.requirement_code,d.sha256,d.size_bytes) for d in self.repo.documents(aid) if d.is_uploaded)
  payload=repr((x.given_names,x.family_name,x.birth_date,x.nationality_code,x.gender,x.address,x.city,x.country_code,x.phone_number,x.email)).encode();manifest=json.dumps(docs,separators=(',',':')).encode()
  snap=SubmissionSnapshot(uuid4().hex,aid,x.row_version,sha256(payload).hexdigest(),sha256(manifest).hexdigest(),n);self.repo.add_snapshot(snap)
  y=x.submitted(n);self.repo.save(y,x.row_version);self._audit(account,'application.submitted',aid);return y
 @transactional
 def begin_upload(self,account,aid,requirement_code,filename,content_type,total_bytes,total_chunks,expected_sha256=None):
  x=self.queries.owned(account,aid,lock=True)
  x.ensure_editable()
  rs={r.code:r for r in self.catalog_repo.requirements(x.campaign_id)}
  ensure_document_is_expected(rs,requirement_code)
  ensure_document_type_is_allowed(content_type)
  u=UploadSession.open(uuid4().hex,aid,requirement_code,PurePath(filename).name[:180] or 'document',content_type,total_bytes,total_chunks,expected_sha256,self.MAX_BYTES,self.now());self.repo.create_upload(u);self._audit(account,'application.upload.started',aid,{'upload_id':u.id,'total_bytes':total_bytes});return u
 @transactional
 def upload_chunk(self,account,aid,uid,index,payload):
  x=self.queries.owned(account,aid,lock=True);x.ensure_editable();u=self.repo.upload(uid)
  if not u or u.application_id!=aid:raise ValueError('application_upload_not_found')
  u.ensure_accepts_chunk(index,payload,self.now())
  digest=sha256(payload).hexdigest()
  self.repo.save_chunk(uid,index,len(payload),digest)  # refuses a conflicting chunk before the stored bytes are touched
  self.storage.put(f'application-chunks/{uid}/{index:04d}',payload,content_type='application/octet-stream');return {'upload_id':uid,'chunk_index':index,'sha256':digest}
 @transactional
 def complete_resumable_upload(self,account,aid,uid):
  x=self.queries.owned(account,aid,lock=True);x.ensure_editable();u=self.repo.upload(uid)
  if not u or u.application_id!=aid:raise ValueError('application_upload_not_found')
  u.ensure_not_completed()
  chunks=self.repo.chunks(uid)
  u.ensure_all_chunks_received(chunks)
  payload=b''.join(self.storage.read(f'application-chunks/{uid}/{i:04d}') for i in range(u.total_chunks))
  u.ensure_assembled_payload_matches(payload)
  d=self.upload(account,aid,u.requirement_code,u.original_name,u.content_type,payload);self.repo.complete_upload(uid,self.now())
  for i in range(u.total_chunks):self.storage.delete(f'application-chunks/{uid}/{i:04d}')
  return d
