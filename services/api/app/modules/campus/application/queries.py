"""Read side of campus: never writes."""
from __future__ import annotations
import re
from dataclasses import replace
from uuid import uuid4
from app.modules.campus.domain.model import *
from app.modules.access_control.application.contracts import DEFAULTS,Permission as P,default_rights
from app.modules.campus.domain.policies import ensure_can_assign_role,ensure_can_manage_member,ensure_granted,ensure_in_reach,is_limited_to_own_units


class CampusQueries:
    def __init__(self,repo,now,audit=None,rights_source=None): self.repo=repo;self.now=now;self.audit=audit;self.rights_source=rights_source
    def ensure_writable(self,institution_id):
        x=self.repo.institution(institution_id)
        if not x: raise ValueError('campus_institution_not_found')
        if not is_active_institution(x.state): raise PermissionError('campus_institution_not_writable')
        return x
    def _descendant_unit_ids(self,institution_id,root_id):
        units=self.repo.list_units(institution_id); children={}
        for u in units: children.setdefault(u.parent_id,[]).append(u.id)
        seen={root_id}; stack=[root_id]
        while stack:
            for child in children.get(stack.pop(),[]):
                if child not in seen: seen.add(child);stack.append(child)
        return seen
    def rights(self,m):
        """What this institution allows the member to do."""
        if self.rights_source:return self.rights_source.rights_of(m.institution_id,m.account_id)
        return default_rights(m.role.value,frozenset(self._descendant_unit_ids(m.institution_id,m.unit_id)) if m.unit_id else None)
    def units_where(self,actor_id,institution_id,permission):
        """Where the member may do this: None without limit. Refused when nowhere."""
        units=self.rights(self.membership(actor_id,institution_id)).units_for(permission)
        ensure_granted(units is None or bool(units))
        return units
    def may_somewhere(self,actor_id,institution_id,permission):return self.rights(self.membership(actor_id,institution_id)).allows_somewhere(permission)
    def colleagues_who_may(self,institution_id,permission,unit_id):
        """Active members who hold this permission for the unit."""
        rows=(m for m in self.repo.list_members(institution_id) if is_active_membership(m.state))
        return tuple(m for m in rows if self.rights(m).allows_for(permission,unit_id))
    def is_student(self,actor_id,institution_id):return self.membership(actor_id,institution_id).is_student
    def holder(self,actor_id,institution_id,permission):
        """The member, if they may do this somewhere."""
        m=self.membership(actor_id,institution_id);ensure_granted(self.rights(m).allows_somewhere(permission));return m
    def allowed(self,actor_id,institution_id,permission,unit_id=None):
        """The member, once the permission is checked for this unit (or for the whole institution)."""
        m=self.holder(actor_id,institution_id,permission);rights=self.rights(m)
        ensure_in_reach(rights.allows(permission) or rights.allows_for(permission,unit_id))
        return m
    def role_permissions(self,institution_id,role):
        if self.rights_source:return self.rights_source.role_permissions(institution_id,role.value)
        return DEFAULTS[role.value]
    def assert_can_assign_role(self,actor,target_role):
        ensure_can_assign_role(actor.role,target_role,self.rights(actor).everywhere(),self.role_permissions(actor.institution_id,target_role))
    def assert_can_manage(self,actor,current_role):
        ensure_can_manage_member(actor.role,current_role,self.rights(actor).everywhere(),self.role_permissions(actor.institution_id,current_role))
    def membership(self,actor_id,institution_id):
        m=self.repo.membership(institution_id,actor_id)
        if not m or not is_active_membership(m.state):raise PermissionError('campus_membership_required')
        return m
    def institution(self,actor_id,institution_id):self.membership(actor_id,institution_id);return self.repo.institution(institution_id)
    def list_members(self,actor_id,institution_id):
        actor=self.membership(actor_id,institution_id)
        units=self.rights(actor).units_for(P.MEMBERS_VIEW);members=self.repo.list_members(institution_id)
        return tuple(m for m in members if units is None or m.account_id==actor_id or (m.unit_id and m.unit_id in units))
    def overview(self,actor_id,institution_id):
        self.membership(actor_id,institution_id);return self.repo.overview(institution_id)
    def my_institutions(self,actor_id):return self.repo.institutions_for_account(actor_id)
    def units_of(self,actor_id,institution_id):
        actor=self.membership(actor_id,institution_id); rows=self.repo.list_units(institution_id)
        if not is_limited_to_own_units(actor.role):return rows
        allowed=self._descendant_unit_ids(institution_id,actor.unit_id) if actor.unit_id else set()
        return tuple(row for row in rows if row.id in allowed)
    def periods_of(self,actor_id,institution_id):
        self.membership(actor_id,institution_id); return self.repo.list_periods(institution_id)
    def cohorts_of(self,actor_id,institution_id):
        actor=self.membership(actor_id,institution_id); rows=self.repo.list_cohorts(institution_id)
        if not is_limited_to_own_units(actor.role):return rows
        allowed=self._descendant_unit_ids(institution_id,actor.unit_id) if actor.unit_id else set()
        return tuple(row for row in rows if row.program_unit_id in allowed)
