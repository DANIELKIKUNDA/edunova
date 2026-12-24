"""Write side of campus_services: each command is one transaction."""
from app.shared.application.ports.unit_of_work import transactional
"""Opt-in alumni: tenant-specific consent and explicit institutional verification."""
from app.modules.campus.application.contracts import MemberRole, MemberStatus
from app.modules.campus_services.application.ports import CampusAccess
from app.modules.campus_services.domain.policies import (alumni_decision_reference, alumni_opportunity, alumni_profile,
    ensure_alumni_opportunity_version)

_ADMINS = frozenset({MemberRole.OWNER, MemberRole.RECTOR, MemberRole.ADMIN, MemberRole.ACADEMIC_ADMIN})


class CampusAlumniCommands:
    def __init__(self, queries, unit_of_work, repo, campus: CampusAccess, now, audit=None):
        self.queries = queries
        self.unit_of_work = unit_of_work
        self.repo, self.campus, self.now, self.audit = repo, campus, now, audit
    def _audit(self, account, action, target_id):
        if self.audit:
            self.audit.write(actor_id=account, action=action,
                             entity_type='campus_alumni', entity_id=target_id, metadata={})
    @transactional
    def apply(self, account, institution, *, display_name, program_name, graduation_year,
              headline='', visible=False, expected_version=0):
        self.queries.member(account, institution)
        profile = alumni_profile(display_name, program_name, graduation_year, headline, visible,
                                 expected_version, self.now().year)
        result = self.repo.apply(institution, account, profile, expected_version, self.now())
        self._audit(account, 'alumni.profile.submitted', result['id'])
        return result
    @transactional
    def decide(self, account, institution, profile_id, expected_version, decision, reference):
        self.queries.staff(account, institution)
        reference = alumni_decision_reference(decision, reference, expected_version)
        result = self.repo.decide(institution, profile_id, account, expected_version,
                                  decision, reference, self.now())
        self._audit(account, 'alumni.profile.' + decision, profile_id)
        return result
    @transactional
    def post_opportunity(self, account, institution, title, description, application_url=''):
        self.queries.staff(account, institution)
        title, description, application_url = alumni_opportunity(title, description, application_url)
        result = self.repo.post_opportunity(institution, account, title, description, application_url, self.now())
        self._audit(account, 'alumni.opportunity.published', result['id'])
        return result
    @transactional
    def withdraw_opportunity(self, account, institution, id, expected_version):
        self.queries.staff(account, institution)
        ensure_alumni_opportunity_version(expected_version)
        result = self.repo.withdraw_opportunity(institution, id, expected_version, self.now())
        self._audit(account, 'alumni.opportunity.withdrawn', id)
        return result
