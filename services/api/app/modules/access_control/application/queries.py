"""Read side: who may do what, and the settings screen. Never writes."""
from app.modules.access_control.application.ports import AccessRepository, CampusAccess, People
from app.modules.access_control.domain.catalog import CATALOG, DEFAULTS, FIXED_ROLES, MODELS, WATCHED_PAIRS, Permission
from app.modules.access_control.domain.model import (
    Profile, Rights, ensure_allowed, function_grant, is_staff, role_grants)


class AccessQueries:
    def __init__(self, repo: AccessRepository, campus: CampusAccess, people: People):
        self.repo = repo
        self.campus = campus
        self.people = people

    def profile(self, institution, key):
        return self.repo.profile(institution, key) or Profile.starting(institution, key)

    def role_permissions(self, institution, role):
        return self.profile(institution, role).permissions

    def rights_of(self, institution, account) -> Rights:
        member = self.campus.active_member(institution, account)
        return self._rights(institution, member) if member else Rights()

    def _rights(self, institution, member):
        role = member.role.value
        grants = role_grants(role, self.profile(institution, role).permissions, self._units(institution, member.unit_id))
        if role in FIXED_ROLES:
            return Rights(grants)
        extra = tuple(function_grant(self.profile(institution, a.profile_key), self._units(institution, a.unit_id))
                      for a in self.repo.assignments(institution, member.account_id))
        return Rights(grants + extra)

    def _units(self, institution, unit_id):
        return self.campus.unit_subtree_ids(institution, unit_id) if unit_id else None

    def mine(self, actor, institution):
        member = self.campus.active_member(institution, actor)
        if not member:
            raise PermissionError('campus_membership_required')
        titles = [self.profile(institution, member.role.value).title]
        titles += [self.profile(institution, a.profile_key).title for a in self.repo.assignments(institution, actor)]
        return {'titles': titles, 'permissions': sorted(self._rights(institution, member).somewhere())}

    def settings(self, actor, institution):
        ensure_allowed(self.rights_of(institution, actor), Permission.SETTINGS_ACCESS_VIEW)
        saved = {p.key: p for p in self.repo.profiles(institution)}
        profiles = [saved.get(role) or Profile.starting(institution, role) for role in DEFAULTS]
        profiles += [p for p in saved.values() if p.custom]
        return {'permissions': [{'code': i.code, 'module': i.module, 'group': i.group, 'writes': i.writes, 'own_courses': i.own_courses,
                                 'needs': sorted(i.needs), 'label': i.label, 'limitable': i.limitable,
                                 'sensitive': i.sensitive} for i in CATALOG],
                'profiles': [profile_view(p) for p in profiles],
                'watched_pairs': [{'codes': [a, b], 'message': message} for a, b, message in WATCHED_PAIRS],
                'models': [{'code': code, 'label': label} for code, (label, _) in MODELS.items()],
                'members': [{'account_id': m.account_id, 'role': m.role.value,
                             'name': self.people(institution, m.account_id)}
                            for m in self.campus.active_members(institution) if is_staff(m.role.value)],
                'assignments': [self._assignment_view(institution, a) for a in self.repo.assignments(institution)]}

    def _assignment_view(self, institution, assignment):
        unit = self.campus.unit_label(institution, assignment.unit_id) if assignment.unit_id else None
        return {'id': assignment.id, 'account_id': assignment.account_id, 'profile_key': assignment.profile_key,
                'unit_id': assignment.unit_id, 'unit': unit.name if unit else None}


def profile_view(profile):
    return {'key': profile.key, 'title': profile.title, 'custom': profile.custom,
            'fixed': profile.key in FIXED_ROLES, 'permissions': sorted(profile.permissions),
            'row_version': profile.row_version}
