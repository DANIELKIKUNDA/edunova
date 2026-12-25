"""Read side of the content factory: never writes."""
from __future__ import annotations
from datetime import UTC, datetime
from ..domain.model import RUN_LIST_LIMIT, WORKER_SCAN_LIMIT
from ..domain.policies import holds_factory_role


class ContentFactoryQueries:
    def __init__(self,repo,editorial,now=lambda:datetime.now(UTC)): self.repo=repo; self.editorial=editorial; self.now=now
    def member(self,actor,*roles):
        m=self.editorial.member(actor)
        if not holds_factory_role(m.role,roles): raise PermissionError('content_factory_role_required')
        return m
    def run(self,id):
        r=self.repo.get_run(id)
        if not r: raise ValueError('content_factory_run_not_found')
        return r
    def detail(self,actor_id,run_id): self.member(actor_id); r=self.run(run_id); return {'run':r,'assets':self.repo.assets(run_id),'evidence':self.repo.evidence(run_id),'gates':self.repo.gates(run_id)}
    def review_package(self,actor_id,run_id):
        self.member(actor_id); run=self.run(run_id); assets=self.repo.assets(run_id); evidence=self.repo.evidence(run_id); by_asset={e.asset_id:e for e in evidence}
        return {'run':run,'items':tuple({'asset':a,'evidence':by_asset.get(a.id)} for a in assets),'gates':self.repo.gates(run_id),'publication_allowed':False,'required_next_state':'human_review'}
    def list_runs(self,actor_id,limit=RUN_LIST_LIMIT): self.member(actor_id); return self.repo.list_runs(limit)
    def runs_to_process(self,limit=WORKER_SCAN_LIMIT):
        now=self.now(); return tuple(r for r in self.repo.list_runs(limit) if r.awaits_processing or r.awaits_reclaim(now))
