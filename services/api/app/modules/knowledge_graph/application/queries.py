"""Read side of knowledge_graph: never writes."""
from __future__ import annotations
from dataclasses import replace
from hashlib import sha256
from uuid import uuid4
from app.modules.knowledge_graph.domain.model import *
from app.modules.knowledge_graph.domain.policies import (
 ASSESSMENT_PREREQUISITE_DEPTH,ASSESSMENT_TRANSFER_DEPTH,CYCLE_CHECKED_STATES,DEFAULT_WALK_DEPTH,DEPENDENCY_KINDS,LINKABLE_NODE_KINDS,
 MAX_WALK_DEPTH,PENDING_REVIEW_STATES,bounded_mastery,mastery_action,root_cause_score)


class KnowledgeGraphQueries:
 def __init__(self,repo,now):self.repo=repo;self.now=now
 def prerequisites(self,tenant,concept_id,max_depth=DEFAULT_WALK_DEPTH):return self._walk(tenant,concept_id,max_depth,reverse=True)
 def dependents(self,tenant,concept_id,max_depth=DEFAULT_WALK_DEPTH):return self._walk(tenant,concept_id,max_depth,reverse=False)
 def _walk(self,tenant,start,max_depth,reverse):
  rels=[r for r in self.repo.relations(tenant) if r.state==GovernanceState.PUBLISHED and r.kind in DEPENDENCY_KINDS];q=[(start,(),(),0)];seen={start};out=[]
  while q:
   cur,np,rp,d=q.pop(0)
   if d>=max_depth:continue
   for r in rels:
    nxt=(r.source_id if r.target_id==cur else None) if reverse else (r.target_id if r.source_id==cur else None)
    if nxt and nxt not in seen:seen.add(nxt);path=np+(nxt,);kinds=rp+(r.kind.value,);out.append(LearningDependency(nxt,d+1,path,kinds));q.append((nxt,path,kinds,d+1))
  return tuple(out)
 def root_cause_candidates(self,tenant,concept_id,weak_concepts):
  weak=set(weak_concepts);deps=self.prerequisites(tenant,concept_id,MAX_WALK_DEPTH);rank=[]
  for d in deps:
   if d.concept_id in weak:rank.append({'concept_id':d.concept_id,'distance':d.distance,'score':root_cause_score(d.distance),'reason':'published_prerequisite_and_observed_weakness'})
  return tuple(sorted(rank,key=lambda x:(-x['score'],x['distance'])))
 def assessment_context(self,tenant,concept_id):
  pre=self.prerequisites(tenant,concept_id,ASSESSMENT_PREREQUISITE_DEPTH);deps=self.dependents(tenant,concept_id,ASSESSMENT_TRANSFER_DEPTH)
  return {'target':concept_id,'prerequisites':[x.concept_id for x in pre],'transfer_targets':[x.concept_id for x in deps],'instruction':'Generate from validated source content; use graph only to select concepts, never as an unsourced answer key.'}
 def learning_sequence(self,tenant,concept_id):
  deps=list(self.prerequisites(tenant,concept_id,MAX_WALK_DEPTH));deps.sort(key=lambda x:-x.distance);return tuple([x.concept_id for x in deps]+[concept_id])
 def graph_health(self,tenant):
  ns=self.repo.nodes(tenant);rs=self.repo.relations(tenant);published=[r for r in rs if r.state==GovernanceState.PUBLISHED];candidates=[r for r in rs if r.state==GovernanceState.CANDIDATE]
  orphan=[n.id for n in ns if n.kind in LINKABLE_NODE_KINDS and not any(r.source_id==n.id or r.target_id==n.id for r in published)]
  return {'nodes':len(ns),'relations':len(rs),'published_relations':len(published),'candidate_relations':len(candidates),'orphan_concepts':orphan,'review_backlog':sum(1 for c in self.repo.all_candidates(tenant) if c.state in PENDING_REVIEW_STATES)}
 def prerequisite_plan(self,tenant,concept_id,mastery):
  mastery={str(k):float(v) for k,v in mastery.items()};seq=self.learning_sequence(tenant,concept_id);items=[]
  for pos,cid in enumerate(seq):
   score=bounded_mastery(mastery.get(cid,0.0));items.append({'concept_id':cid,'order':pos+1,'mastery':score,'action':mastery_action(score),'reason':'published_dependency_order'})
  return tuple(items)
 def find_node(self,tenant,label,course_id):
  norm=label.strip().casefold();return next((n for n in self.repo.nodes(tenant) if n.label.casefold()==norm and (not course_id or n.course_id==course_id)),None)
 def would_cycle(self,tenant,source,target):
  rels=[r for r in self.repo.relations(tenant) if r.state in CYCLE_CHECKED_STATES and r.kind in DEPENDENCY_KINDS];adj={}
  for r in rels:adj.setdefault(r.source_id,[]).append(r.target_id)
  q=[target];seen=set()
  while q:
   x=q.pop()
   if x==source:return True
   if x in seen:continue
   seen.add(x);q.extend(adj.get(x,()))
  return False
