"""Read side of commerce: never writes."""
from __future__ import annotations
import json
from datetime import timedelta
from uuid import uuid4, uuid5, NAMESPACE_URL
from app.modules.commerce.domain.commercial import *
from app.modules.campus.application.contracts import MemberRole
from app.modules.commerce.application.campus_access import CampusAccess

ADMIN_ROLES={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN}


class CommercialQueries:
    def __init__(self, repo, campus: CampusAccess, now, audit=None, platform=None): self.repo=repo; self.campus=campus; self.now=now; self.audit=audit; self.platform=platform
    def platform_finance(self,actor_id):
        m=self.platform.membership(actor_id) if self.platform else None
        ensure_may_manage_partner_money(m.permissions if m and m.active else ())
    def admin(self,institution_id,actor_id):
        m=self.campus.active_member(institution_id,actor_id)
        if not m or m.role not in ADMIN_ROLES: raise PermissionError('campus_commerce_admin_required')
    def license_status(self,institution_id):
        lic=self.repo.current_license(institution_id); active=self.campus.active_student_count(institution_id); now=self.now()
        return {'license':lic,'effective_state':lic.effective_state(now).value if lic else None,'active_students':active,'permitted':bool(lic and lic.permits(now,active)),'seat_overage':max(0,active-(lic.seats if lic else 0))}
    def reconcile_provider(self,*,provider,expected_payments,provider_records):
        # expected/provider records: iterable of {'reference': str, 'amount_cdf': int}
        exp={x['reference']:int(x['amount_cdf']) for x in expected_payments}; got={x['reference']:int(x['amount_cdf']) for x in provider_records}
        missing=tuple(sorted(set(exp)-set(got)));unknown=tuple(sorted(set(got)-set(exp)));mismatch=tuple(sorted(k for k in set(exp)&set(got) if exp[k]!=got[k]))
        return ReconciliationResult(provider,len(exp),len(set(exp)&set(got))-len(mismatch),missing,mismatch,unknown)
