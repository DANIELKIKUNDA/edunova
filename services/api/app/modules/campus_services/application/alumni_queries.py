"""Read side of campus_services: never writes."""
from urllib.parse import urlsplit
from ipaddress import ip_address
from app.modules.campus.application.contracts import MemberRole, MemberStatus
from app.modules.campus_services.application.ports import CampusAccess

_ADMINS = frozenset({MemberRole.OWNER, MemberRole.RECTOR, MemberRole.ADMIN, MemberRole.ACADEMIC_ADMIN})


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
        if status == MemberStatus.ACTIVE:
            return
        # An explicit access revocation/suspension takes precedence over alumni status.
        if status in {MemberStatus.REVOKED, MemberStatus.SUSPENDED}:
            raise PermissionError('alumni_membership_revoked')
        # Previously verified alumni keep access to their alumni network after
        # academic membership has expired, but not to campus staff endpoints.
        p = self.repo.own(institution, account)
        if not p or p['status'] != 'verified':
            raise PermissionError('alumni_verified_membership_required')
    def staff(self, account, institution):
        m = self.member(account, institution)
        if m.role not in _ADMINS:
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
            if status in (MemberStatus.REVOKED, MemberStatus.SUSPENDED):
                continue
            result.append({'institution_id': institution, 'name': self.campus.institution_name(institution)})
        return result
    def my_profile(self, account, institution):
        self._viewer(account, institution) if self.repo.own(institution, account) else self.member(account, institution)
        return self.repo.own(institution, account)
    def pending(self, account, institution):
        self.staff(account, institution)
        return self.repo.pending(institution)
    def directory(self, account, institution):
        self._viewer(account, institution)
        return self.repo.directory(institution)
    def opportunities(self, account, institution):
        self._viewer(account, institution)
        return self.repo.opportunities(institution)
