"""Read side of platform governance: never writes."""
from __future__ import annotations
from app.modules.platform_governance.domain.model import PlatformRole


class PlatformGovernanceQueries:
 def __init__(self,repo,now,audit=None):self.repo=repo;self.now=now;self.audit=audit
 def membership(self,account_id):return self.repo.get(account_id)
 def require(self,account_id,permission):
  m=self.repo.get(account_id)
  if not m or not m.active or permission not in m.permissions:raise PermissionError('platform_permission_denied')
  return m
 def dashboard(self,account_id):
  m=self.repo.get(account_id)
  if not m or not m.active:raise PermissionError('platform_permission_denied')
  return {'role':m.role.value,'permissions':sorted(m.permissions),'sections':self._sections(m.role)}
 def _sections(self,r):
  return {
   PlatformRole.OWNER:['universities','users','premium','revenue','growth','platform_health','security_alerts'],
   PlatformRole.PLATFORM_ADMIN:['institutions','accounts','configuration','operations','incidents'],
   PlatformRole.FINANCE_COMMERCIAL:['payments','premium','campus_licenses','revenue','settlements','reconciliation'],
   PlatformRole.CONTENT_EDITORIAL:['drafts','reviews','publications','sources','ocr','editorial_backlog'],
   PlatformRole.SUPPORT_OPERATOR:['tickets','service_status','diagnostics','incidents','escalations'],
   PlatformRole.SECURITY_AUDIT:['risky_sessions','security_events','audit_ledger','mfa','revocations','alerts'],
   PlatformRole.READ_ONLY_ANALYST:['global_kpis','cohorts','trends','usage','reports'],
  }[r]
 def memberships(self,account_id):
  self.require(account_id,'platform.roles.manage'); return self.repo.list()
