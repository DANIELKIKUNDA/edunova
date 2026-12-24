"""Read side of publication: never writes."""
from __future__ import annotations
import json,hashlib
from dataclasses import replace
from datetime import UTC,datetime
from uuid import uuid4
from app.modules.editorial.application.contracts import EditorialRole, EditorialState
from app.modules.publication.domain.model import PublicationRelease,ReleaseState,RolloutMode,CatalogSnapshot


class PublicationQueries:
 def __init__(self,repo,editorial_repo,library_repo,audit=None,now=lambda:datetime.now(UTC)): self.repo=repo; self.editorial_repo=editorial_repo; self.library_repo=library_repo; self.audit=audit; self.now=now
 def actor(self,id):
  m=self.editorial_repo.get_member(id)
  if not m or not m.active or m.role not in {EditorialRole.OWNER,EditorialRole.PUBLISHER}: raise PermissionError('publisher_role_required')
  return m
 def preflight(self,actor_id,item_id,revision_id):
  self.actor(actor_id); i=self.editorial_repo.get_item(item_id); r=self.editorial_repo.get_revision(revision_id)
  checks=[]
  checks.append(('item_exists',bool(i)))
  checks.append(('revision_matches',bool(r and r.item_id==item_id)))
  checks.append(('editorial_published',bool(i and i.state==EditorialState.PUBLISHED)))
  checks.append(('published_revision_matches',bool(i and i.published_revision_id==revision_id)))
  checks.append(('rights_clear',bool(i and i.rights_status.value in {'authorized','public_domain','internal_only'})))
  checks.append(('academic_context',bool(i and i.faculty_domain and i.program and i.level)))
  return {'passed':all(x[1] for x in checks),'checks':[{'code':c,'passed':p} for c,p in checks]}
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
