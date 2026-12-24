"""Write side of pilot_readiness: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional
import hashlib, secrets
from datetime import UTC, datetime, timedelta
from app.modules.pilot_readiness.domain.model import PilotCheck, PilotInvitation


class PilotReadinessCommands:
    def __init__(self, queries, unit_of_work, now=lambda: datetime.now(UTC)):
        self.queries = queries
        self.unit_of_work = unit_of_work
        self.now=now
        # One shared store: both sides of the module must see the same data.
        self._invites, self._events = queries._invites, queries._events
    def create_invitation(self,institution_id:str,role:str,ttl_hours:int=72):
        raw=secrets.token_urlsafe(32); digest=hashlib.sha256(raw.encode()).hexdigest()
        inv=PilotInvitation(digest,institution_id,role,self.now()+timedelta(hours=max(1,min(ttl_hours,168))))
        self._invites[digest]=inv; return raw
    def consume_invitation(self,raw:str):
        digest=hashlib.sha256(raw.encode()).hexdigest(); inv=self._invites.get(digest)
        if not inv or inv.used or inv.expires_at<=self.now(): raise ValueError('invalid_or_expired_invitation')
        used=PilotInvitation(inv.token,inv.institution_id,inv.role,inv.expires_at,True); self._invites[digest]=used; return used
    def track(self,name:str,actor_id:str|None=None,metadata:dict|None=None):
        safe={k:v for k,v in (metadata or {}).items() if k not in {'email','phone','document_text','message'}}
        event={'name':name,'actor_id':actor_id,'metadata':safe,'at':self.now().isoformat()}; self._events.append(event); return event
