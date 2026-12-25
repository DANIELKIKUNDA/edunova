"""Write side of knowledge_graph: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional
from dataclasses import replace
from hashlib import sha256
from uuid import uuid4
from app.modules.knowledge_graph.domain.model import *
from app.modules.knowledge_graph.domain.policies import (
 DEPENDENCY_KINDS,MAX_WALK_DEPTH,PUBLICATION_CYCLE_STATES,bounded_confidence,
 ensure_acyclic,ensure_candidate_is_located,ensure_not_self_relation,ensure_provenance,ensure_publishable,ensure_relation_endpoints)


class KnowledgeGraphCommands:
 def __init__(self, queries, unit_of_work, repo,now):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo;self.now=now
 @transactional
 def create_node(self,tenant,kind,label,description='',course_id=None,source_revision_id=None,source_locator=None,provenance_sha256=None,origin=Origin.HUMAN):
  ensure_provenance(origin,provenance_sha256)
  x=KnowledgeNode(uuid4().hex,tenant,NodeKind(kind),label.strip(),description.strip(),course_id,source_revision_id,source_locator,provenance_sha256,GovernanceState.CANDIDATE,Origin(origin),1,self.now(),self.now());self.repo.save_node(x);return x
 @transactional
 def propose_relation(self,tenant,source_id,target_id,kind,rationale,confidence,actor,origin=Origin.HUMAN,source_revision_id=None,provenance_sha256=None):
  ensure_not_self_relation(source_id,target_id)
  if not self.repo.node(tenant,source_id) or not self.repo.node(tenant,target_id):raise ValueError('node_not_found')
  ensure_provenance(Origin(origin),provenance_sha256)
  ensure_acyclic(RelationKind(kind),lambda:self.queries.would_cycle(tenant,source_id,target_id))
  x=KnowledgeRelation(uuid4().hex,tenant,source_id,target_id,RelationKind(kind),rationale.strip(),bounded_confidence(confidence),GovernanceState.CANDIDATE,Origin(origin),source_revision_id,provenance_sha256,1,actor,None,self.now(),self.now());self.repo.save_relation(x);return x
 @transactional
 def validate_relation(self,tenant,id,reviewer):
  x=self.repo.relation(tenant,id)
  if not x:raise ValueError('relation_not_found')
  y=x.validated(reviewer,self.now());self.repo.save_relation(y);return y
 @transactional
 def publish_relation(self,tenant,id,actor,high_stakes=False):
  self.repo.lock_relations(tenant)  # two opposite relations cannot be published side by side
  x=self.repo.relation(tenant,id)
  ensure_publishable(x,high_stakes)
  ensure_acyclic(x.kind,lambda:self.queries.would_cycle(tenant,x.source_id,x.target_id,PUBLICATION_CYCLE_STATES))
  y=replace(x,state=GovernanceState.PUBLISHED,version=x.version+1,updated_at=self.now());self.repo.save_relation(y);return y
 @transactional
 def start_extraction(self,tenant,source_revision_id,source_sha256,course_id,actor,candidates):
  b=ExtractionBatch.open(uuid4().hex,tenant,source_revision_id,source_sha256,course_id,actor,len(candidates),self.now());self.repo.save_batch(b)
  out=[];seen=set()
  for raw in candidates:
   locator=str(raw.get('source_locator','')).strip();confidence=bounded_confidence(int(raw.get('confidence',0)));ctype=str(raw.get('candidate_type','node'))
   ensure_candidate_is_located(locator)
   key='|'.join([ctype,str(raw.get('label','')).strip().lower(),str(raw.get('source_label','')).strip().lower(),str(raw.get('target_label','')).strip().lower(),str(raw.get('kind','')).lower(),source_sha256,locator]);fp=sha256(key.encode()).hexdigest()
   if fp in seen:continue
   seen.add(fp);c=ExtractionCandidate(uuid4().hex,b.id,tenant,ctype,str(raw.get('label','')).strip(),raw.get('source_label'),raw.get('target_label'),str(raw.get('kind','concept')),str(raw.get('rationale','')).strip(),locator,confidence,fp,ExtractionState.DRAFT,None,None,self.now(),self.now());self.repo.save_candidate(c);out.append(c)
  return b,tuple(out)
 @transactional
 def submit_extraction_review(self,tenant,batch_id,actor):
  b=self.repo.batch(tenant,batch_id)
  if not b:raise ValueError('batch_not_found')
  y=b.submitted(self.now());self.repo.save_batch(y);return y
 @transactional
 def accept_candidate(self,tenant,candidate_id,reviewer,high_stakes=False):
  c=self.repo.candidate(tenant,candidate_id);b=self.repo.batch(tenant,c.batch_id) if c else None
  if not c or not b:raise ValueError('candidate_not_found')
  c.ensure_undecided()
  b.ensure_decision_allowed(reviewer)
  c.ensure_confident_enough(high_stakes)
  c.ensure_supported_type()
  if c.candidate_type=='node':
   existing=self.queries.find_node(tenant,c.label,b.course_id);nid=existing.id if existing else self.create_node(tenant,c.kind,c.label,course_id=b.course_id,source_revision_id=b.source_revision_id,source_locator=c.source_locator,provenance_sha256=b.source_sha256,origin=Origin.SOURCE_EXTRACTION).id
   y=replace(c,state=ExtractionState.ACCEPTED,created_node_id=nid,updated_at=self.now())
  else:
   a=self.queries.find_node(tenant,c.source_label or '',b.course_id);z=self.queries.find_node(tenant,c.target_label or '',b.course_id)
   ensure_relation_endpoints(a,z)
   r=self.propose_relation(tenant,a.id,z.id,c.kind,c.rationale,c.confidence,b.created_by,Origin.SOURCE_EXTRACTION,b.source_revision_id,b.source_sha256)
   y=replace(c,state=ExtractionState.ACCEPTED,created_relation_id=r.id,updated_at=self.now())
  self.repo.decide_candidate(y,expected_state=c.state);return y
 @transactional
 def reject_candidate(self,tenant,candidate_id,reviewer):
  c=self.repo.candidate(tenant,candidate_id);b=self.repo.batch(tenant,c.batch_id) if c else None
  if not c or not b:raise ValueError('candidate_not_found')
  c.ensure_undecided()
  b.ensure_in_review()  # refusing publishes nothing, so the extractor may do it
  y=replace(c,state=ExtractionState.REJECTED,updated_at=self.now());self.repo.decide_candidate(y,expected_state=c.state);return y
 @transactional
 def create_snapshot(self,tenant,actor,reason='manual'):
  import json
  nodes=sorted(self.repo.nodes(tenant),key=lambda x:x.id);rels=sorted((r for r in self.repo.relations(tenant) if r.is_published),key=lambda x:x.id)
  canonical={'nodes':[{'id':n.id,'kind':n.kind.value,'label':n.label,'version':n.version,'state':n.state.value,'provenance':n.provenance_sha256} for n in nodes], 'relations':[{'id':r.id,'source':r.source_id,'target':r.target_id,'kind':r.kind.value,'version':r.version,'confidence':r.confidence,'provenance':r.provenance_sha256} for r in rels]}
  digest=sha256(json.dumps(canonical,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest();prev=self.repo.latest_snapshot(tenant);seq=(prev.sequence+1) if prev else 1
  if prev and prev.content_sha256==digest:return prev
  if prev:self.repo.save_snapshot(replace(prev,state=SnapshotState.SUPERSEDED))
  x=GraphSnapshot(uuid4().hex,tenant,seq,digest,len(nodes),len(rels),reason.strip() or 'manual',actor,SnapshotState.ACTIVE,self.now());self.repo.save_snapshot(x);return x
 @transactional
 def impact_analysis(self,tenant,relation_id,max_depth=MAX_WALK_DEPTH):
  r=self.repo.relation(tenant,relation_id)
  if not r:raise ValueError('relation_not_found')
  if r.kind not in DEPENDENCY_KINDS:return ()
  snap=self.repo.latest_snapshot(tenant);out=[];seen=set()
  for d in (LearningDependency(r.target_id,0,(r.target_id,),()),)+self.queries.dependents(tenant,r.target_id,max_depth):
   if d.concept_id in seen:continue
   seen.add(d.concept_id);path=(r.source_id,r.target_id)+d.path if d.distance else (r.source_id,r.target_id)
   x=GraphImpact(uuid4().hex,tenant,r.id,'dependency_change',d.concept_id,d.distance,path,snap.id if snap else None,self.now());self.repo.save_impact(x);out.append(x)
  return tuple(out)
 @transactional
 def retire_relation(self,tenant,id,actor,expected_version=None):
  x=self.repo.relation(tenant,id)
  if not x:raise ValueError('relation_not_found')
  x.ensure_version(expected_version)
  impacts=self.impact_analysis(tenant,id) if x.is_published else ()
  y=replace(x,state=GovernanceState.RETIRED,version=x.version+1,updated_at=self.now());self.repo.save_relation(y);return y,impacts
