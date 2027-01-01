"""Write side: every change of a role is one audited transaction."""
from uuid import uuid4

from app.modules.access_control.application.ports import AccessRepository, CampusAccess
from app.modules.access_control.application.queries import AccessQueries, profile_view
from app.modules.access_control.domain.catalog import Permission, model_titles
from app.modules.access_control.domain.model import (
    Assignment, Profile, ensure_allowed, ensure_not_already_given, ensure_within_reach)
from app.shared.application.ports.unit_of_work import transactional


class AccessCommands:
    def __init__(self, queries: AccessQueries, unit_of_work, repo: AccessRepository, campus: CampusAccess, now, audit):
        self.queries = queries
        self.unit_of_work = unit_of_work
        self.repo = repo
        self.campus = campus
        self.now = now
        self.audit = audit

    def _manager(self, actor, institution, permission=Permission.SETTINGS_ACCESS):
        rights = self.queries.rights_of(institution, actor)
        ensure_allowed(rights, permission)
        return rights

    def _audit(self, actor, action, institution, target, **details):
        self.audit.write(actor_id=actor, action='access.' + action, entity_type='access_profile', entity_id=target,
                         metadata={'institution_id': institution, **details})

    @transactional
    def create_profile(self, actor, institution, title, permissions):
        rights = self._manager(actor, institution)
        profile = Profile.create(institution, 'p_' + uuid4().hex, title, permissions, actor, self.now())
        ensure_within_reach(rights, profile.permissions)
        self.repo.save_profile(profile)
        self._audit(actor, 'profile.created', institution, profile.key, permissions=sorted(profile.permissions))
        return profile_view(profile)

    @transactional
    def change_profile(self, actor, institution, key, title, permissions, expected_version):
        rights = self._manager(actor, institution)
        before = self.queries.profile(institution, key)
        after = before.change(title, permissions, expected_version, actor, self.now())
        ensure_within_reach(rights, before.permissions, after.permissions)
        self.repo.save_profile(after)
        self._audit(actor, 'profile.changed', institution, key, title=after.title,
                    added=sorted(after.permissions - before.permissions),
                    removed=sorted(before.permissions - after.permissions))
        return profile_view(after)

    @transactional
    def apply_model(self, actor, institution, code):
        self._manager(actor, institution)
        for role, title in model_titles(code).items():
            self.repo.save_profile(self.queries.profile(institution, role).retitled(title, actor, self.now()))
        self._audit(actor, 'model.applied', institution, code)

    @transactional
    def assign(self, actor, institution, account, key, unit_id=None):
        rights = self._manager(actor, institution, Permission.SETTINGS_ASSIGN)
        profile = self.queries.profile(institution, key)
        ensure_within_reach(rights, profile.permissions)
        assignment = Assignment.give(
            uuid4().hex, institution, self.campus.active_member(institution, account), profile,
            self.campus.unit(institution, unit_id) if unit_id else None, unit_id, actor, self.now())
        ensure_not_already_given(assignment, self.repo.assignments(institution, account))
        self.repo.add_assignment(assignment)
        self._audit(actor, 'function.given', institution, key, account_id=account, unit_id=unit_id)
        return {'id': assignment.id}

    @transactional
    def unassign(self, actor, institution, assignment_id):
        rights = self._manager(actor, institution, Permission.SETTINGS_ASSIGN)
        assignment = self.repo.assignment(institution, assignment_id)
        if not assignment:
            raise ValueError('access_assignment_not_found')
        ensure_within_reach(rights, self.queries.profile(institution, assignment.profile_key).permissions)
        self.repo.remove_assignment(assignment)
        self._audit(actor, 'function.removed', institution, assignment.profile_key, account_id=assignment.account_id)
