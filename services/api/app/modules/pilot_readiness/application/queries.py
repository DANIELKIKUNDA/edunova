"""Read side of pilot_readiness: never writes."""
from __future__ import annotations
import hashlib, secrets
from datetime import UTC, datetime, timedelta
from app.modules.pilot_readiness.domain.model import PilotCheck, PilotInvitation


class PilotReadinessQueries:
    def __init__(self, now=lambda: datetime.now(UTC)):
        self.now=now; self._invites={}; self._events=[]
    def checklist(self, *, institution_configured: bool, academic_structure: bool, staff_ready: bool, students_ready: bool):
        checks=[PilotCheck('institution','Institution configurée',institution_configured),PilotCheck('structure','Structure académique configurée',academic_structure),PilotCheck('staff','Équipe Campus prête',staff_ready),PilotCheck('students','Étudiants importés/invités',students_ready)]
        return {'ready':all(c.ready for c in checks if c.blocking),'checks':[c.__dict__ if hasattr(c,'__dict__') else {'code':c.code,'label':c.label,'ready':c.ready,'blocking':c.blocking} for c in checks]}
    def diagnostic(self,version:str,request_id:str|None=None):
        return {'product':'EduNova','version':version,'request_id':request_id,'generated_at':self.now().isoformat(),'privacy':'No private document/chat content included.'}
