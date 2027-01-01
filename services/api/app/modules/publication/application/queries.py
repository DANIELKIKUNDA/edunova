"""Read side of publication: never writes."""
from __future__ import annotations
import json,hashlib
from dataclasses import replace
from datetime import UTC,datetime
from uuid import uuid4
from app.modules.publication.domain.model import PublicationRelease,ReleaseState,RolloutMode,CatalogSnapshot,can_release,release_preflight


class PublicationQueries:
 def __init__(self,repo,editorial_repo,library_repo,audit=None,now=lambda:datetime.now(UTC)): self.repo=repo; self.editorial_repo=editorial_repo; self.library_repo=library_repo; self.audit=audit; self.now=now
 def actor(self,id):
  m=self.editorial_repo.get_member(id)
  if not can_release(m): raise PermissionError('publisher_role_required')
  return m
 def preflight(self,actor_id,item_id,revision_id):
  self.actor(actor_id); i=self.editorial_repo.get_item(item_id); r=self.editorial_repo.get_revision(revision_id)
  return release_preflight(i,r,item_id,revision_id)
 def verify_snapshot(self,actor_id,release_id):
  self.actor(actor_id); x=self.repo.snapshot(release_id)
  if not x: raise ValueError('snapshot_not_found')
  actual=hashlib.sha256(x.manifest_json.encode()).hexdigest()
  return {'release_id':release_id,'expected_sha256':x.manifest_sha256,'actual_sha256':actual,'integrity_ok':actual==x.manifest_sha256}
 def dashboard(self,actor_id):
  self.actor(actor_id); return self.repo.dashboard()
 def releases(self,actor_id,state=None):
  self.actor(actor_id); return self.repo.list(state)
 def snapshot(self,actor_id,release_id):
  self.actor(actor_id); return self.repo.snapshot(release_id)
