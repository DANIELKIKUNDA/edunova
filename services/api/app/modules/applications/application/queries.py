"""Read side of applications: never writes."""
from app.modules.applications.application.policy import ApplicationPolicy
from dataclasses import replace
from hashlib import sha256
import json,re
from uuid import uuid4
from datetime import timedelta
from pathlib import PurePath
from app.modules.applications.domain.model import *
from app.modules.applications.domain.policies import ensure_review_document_available, ensure_document_integrity


class ApplicationQueries(ApplicationPolicy):
 def __init__(self,repo,catalog_repo,campus_repo,storage,now,audit=None,scanner=None):self.repo=repo;self.catalog_repo=catalog_repo;self.campus_repo=campus_repo;self.storage=storage;self.now=now;self.audit=audit;self.scanner=scanner
 def get(self,aid):return self.repo.get(aid)
 def lock_for_review(self,aid):return self.repo.get_for_update(aid)
 def documents(self,aid):return self.repo.documents(aid)
 def submitted_for_institution(self,i):return self.repo.submitted_for_institution(i)
 def review_document_content(self,aid,did):
  application=self.repo.get(aid)
  ensure_review_document_available(application)
  document=next((d for d in self.repo.documents(aid) if d.id==did and d.is_uploaded),None)
  if not document:raise ValueError('application_document_not_found')
  content=self.storage.read(document.storage_key)
  ensure_document_integrity(document,len(content),sha256(content).hexdigest())
  return document,content
 def own_requirements(self,account,aid):
  application=self.owned(account,aid)
  return self.catalog_repo.requirements(application.campaign_id)
 def own_consents(self,account,aid):
  self.owned(account,aid)
  return self.repo.consents(aid)
 def owned(self,account,aid,*,lock=False):
  x=self.repo.get_for_update(aid) if lock else self.repo.get(aid)
  if not x or x.account_id!=account:raise ValueError('application_not_found')
  return x
 def readiness(self,account,aid):
  x=self.owned(account,aid);rs=self.catalog_repo.requirements(x.campaign_id);docs=self.repo.documents(aid);active={d.requirement_code for d in docs if d.is_uploaded};missing=[]
  if not x.given_names.strip() or not x.family_name.strip():missing.append('identity')
  for r in rs:
   if r.required and r.document_required and r.code not in active:missing.append(r.code)
  return {'application_id':aid,'ready':not missing,'missing':missing,'documents':len(active)}
 def list_mine(self,account):return self.repo.list_by_account(account)
 def detail(self,account,aid):return self.owned(account,aid),self.repo.documents(aid),self.readiness(account,aid)
 def upload_status(self,account,aid,uid):
  self.owned(account,aid);u=self.repo.upload(uid)
  if not u or u.application_id!=aid:raise ValueError('application_upload_not_found')
  chunks=self.repo.chunks(uid);return {'upload_id':uid,'received_chunks':[x[0] for x in chunks],'received_bytes':sum(x[1] for x in chunks),'total_chunks':u.total_chunks,'total_bytes':u.total_bytes,'completed':u.completed_at is not None}
