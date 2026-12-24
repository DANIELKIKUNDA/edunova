"""Read side of the content factory: never writes."""
from __future__ import annotations
from app.modules.editorial.application.contracts import EditorialRole


class ContentFactoryQueries:
    def __init__(self,repo,editorial): self.repo=repo; self.editorial=editorial
    def member(self,actor,*roles):
        m=self.editorial.member(actor)
        if roles and m.role not in roles and m.role!=EditorialRole.OWNER: raise PermissionError('content_factory_role_required')
        return m
    def run(self,id):
        r=self.repo.get_run(id)
        if not r: raise ValueError('content_factory_run_not_found')
        return r
    def detail(self,actor_id,run_id): self.member(actor_id); r=self.run(run_id); return {'run':r,'assets':self.repo.assets(run_id),'evidence':self.repo.evidence(run_id),'gates':self.repo.gates(run_id)}
    def review_package(self,actor_id,run_id):
        self.member(actor_id); run=self.run(run_id); assets=self.repo.assets(run_id); evidence=self.repo.evidence(run_id); by_asset={e.asset_id:e for e in evidence}
        return {'run':run,'items':tuple({'asset':a,'evidence':by_asset.get(a.id)} for a in assets),'gates':self.repo.gates(run_id),'publication_allowed':False,'required_next_state':'human_review'}
    def list_runs(self,actor_id,limit=100): self.member(actor_id); return self.repo.list_runs(limit)
    def runs_to_process(self,limit=200):
        return tuple(r for r in self.repo.list_runs(limit) if r.state.value in {'queued','failed'} and r.attempt<r.max_attempts)
