"""Read side of campus: never writes."""
from __future__ import annotations
import re
from dataclasses import replace
from uuid import uuid4
from app.modules.campus.domain.model import *

WRITE_ROLES={CampusRole.OWNER,CampusRole.RECTOR,CampusRole.ADMIN,CampusRole.ACADEMIC_ADMIN}
STRUCTURE_ROLES=WRITE_ROLES|{CampusRole.FACULTY_ADMIN}
READ_ROLES=set(CampusRole)


class CampusQueries:
    def __init__(self,repo,now,audit=None): self.repo=repo;self.now=now;self.audit=audit
    def ensure_writable(self,institution_id):
        x=self.repo.institution(institution_id)
        if not x: raise ValueError('campus_institution_not_found')
        if x.state!=InstitutionState.ACTIVE: raise PermissionError('campus_institution_not_writable')
        return x
    def _descendant_unit_ids(self,institution_id,root_id):
        units=self.repo.list_units(institution_id); children={}
        for u in units: children.setdefault(u.parent_id,[]).append(u.id)
        seen={root_id}; stack=[root_id]
        while stack:
            for child in children.get(stack.pop(),[]):
                if child not in seen: seen.add(child);stack.append(child)
        return seen
    def assert_scope(self,actor,institution_id,unit_id):
        if actor.role!=CampusRole.FACULTY_ADMIN:return
        if not actor.unit_id:raise PermissionError('campus_scope_forbidden')
        if not unit_id or unit_id not in self._descendant_unit_ids(institution_id,actor.unit_id):raise PermissionError('campus_scope_forbidden')
    def assert_can_assign_role(self,actor,target_role):
        if target_role==CampusRole.OWNER: raise PermissionError('campus_role_escalation_forbidden')
        if actor.role==CampusRole.OWNER:return
        if actor.role==CampusRole.RECTOR and target_role not in {CampusRole.RECTOR,CampusRole.OWNER}:return
        if actor.role in {CampusRole.ADMIN,CampusRole.ACADEMIC_ADMIN} and target_role in {CampusRole.FACULTY_ADMIN,CampusRole.TEACHER,CampusRole.STUDENT,CampusRole.AUDITOR}:return
        if actor.role==CampusRole.FACULTY_ADMIN and target_role in {CampusRole.TEACHER,CampusRole.STUDENT}:return
        raise PermissionError('campus_role_escalation_forbidden')
    def membership(self,actor_id,institution_id,roles=None):
        m=self.repo.membership(institution_id,actor_id)
        if not m or m.state!=MembershipState.ACTIVE:raise PermissionError('campus_membership_required')
        if roles and m.role not in roles:raise PermissionError('campus_role_forbidden')
        return m
    def institution(self,actor_id,institution_id):self.membership(actor_id,institution_id,READ_ROLES);return self.repo.institution(institution_id)
    def list_members(self,actor_id,institution_id):
        actor=self.membership(actor_id,institution_id,READ_ROLES);members=self.repo.list_members(institution_id)
        if actor.role!=CampusRole.FACULTY_ADMIN:return members
        allowed=self._descendant_unit_ids(institution_id,actor.unit_id) if actor.unit_id else set()
        return tuple(m for m in members if m.account_id==actor_id or (m.unit_id and m.unit_id in allowed))
    def overview(self,actor_id,institution_id):
        self.membership(actor_id,institution_id,READ_ROLES);return self.repo.overview(institution_id)
    def my_institutions(self,actor_id):return self.repo.institutions_for_account(actor_id)
    def units_of(self,actor_id,institution_id):
        self.membership(actor_id,institution_id); return self.repo.list_units(institution_id)
    def periods_of(self,actor_id,institution_id):
        self.membership(actor_id,institution_id); return self.repo.list_periods(institution_id)
    def cohorts_of(self,actor_id,institution_id):
        self.membership(actor_id,institution_id); return self.repo.list_cohorts(institution_id)
