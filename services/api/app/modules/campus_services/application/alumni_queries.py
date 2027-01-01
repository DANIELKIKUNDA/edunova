"""Read side of campus_services: never writes."""
from urllib.parse import urlsplit
from ipaddress import ip_address
from app.modules.access_control.application.contracts import Permission as P, may
from app.modules.campus_services.application.ports import CampusAccess
from app.modules.campus_services.domain.policies import (alumni_access_is_revoked,
    holds_active_membership, is_verified_alumni)


class CampusAlumniQueries:
    def __init__(self, repo, campus: CampusAccess, now, audit=None):
        self.repo, self.campus, self.now, self.audit = repo, campus, now, audit
    def _check_tenant(self, institution):
        if not self.campus.is_institution_active(institution):
            raise PermissionError('alumni_institution_inactive')
    def member(self, account, institution):
        self._check_tenant(institution)
        m = self.campus.active_member(institution, account)
        if m:
            return m
        raise PermissionError('alumni_membership_required')
    def _viewer(self, account, institution):
        self._check_tenant(institution)
        status = self.campus.member_status(institution, account)
        if holds_active_membership(status):
            return
        if alumni_access_is_revoked(status):
            raise PermissionError('alumni_membership_revoked')
        # Previously verified alumni keep access to their alumni network after
        # academic membership has expired, but not to campus staff endpoints.
        p = self.repo.own(institution, account)
        if not p or not is_verified_alumni(p['status']):
            raise PermissionError('alumni_verified_membership_required')
    def staff(self, account, institution, permission):
        m = self.member(account, institution)
        if not may(m, permission):
            raise PermissionError('alumni_administrator_required')
    def my_institutions(self, account):
        """Discover only verified personal alumni networks without active enrollment.

        An explicitly suspended/revoked membership always wins. This endpoint
        does not grant new membership or permission to change alumni records.
        """
        result = []
        for institution in self.repo.verified_institutions(account):
            if not self.campus.is_institution_active(institution):
                continue
            status = self.campus.member_status(institution, account)
            if alumni_access_is_revoked(status):
                continue
            result.append({'institution_id': institution, 'name': self.campus.institution_name(institution)})
        return result
    def my_profile(self, account, institution):
        self._viewer(account, institution) if self.repo.own(institution, account) else self.member(account, institution)
        return self.repo.own(institution, account)
    def pending(self, account, institution):
        self.staff(account, institution,P.ALUMNI_VERIFY)
        return self.repo.pending(institution)
    def directory(self, account, institution):
        self._viewer(account, institution)
        return self.repo.directory(institution)
    def opportunities(self, account, institution):
        self._viewer(account, institution)
        return self.repo.opportunities(institution)
