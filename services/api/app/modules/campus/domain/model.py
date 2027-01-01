from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import date, datetime
from enum import StrEnum
import re

class InstitutionState(StrEnum): ACTIVE='active'; SUSPENDED='suspended'; ARCHIVED='archived'
class CampusRole(StrEnum): OWNER='owner'; RECTOR='rector'; ADMIN='admin'; ACADEMIC_ADMIN='academic_admin'; FACULTY_ADMIN='faculty_admin'; TEACHER='teacher'; STUDENT='student'; AUDITOR='auditor'; CASHIER='cashier'; FINANCE_OFFICER='finance_officer'; REGISTRAR='registrar'
class MembershipState(StrEnum): INVITED='invited'; ACTIVE='active'; SUSPENDED='suspended'; REVOKED='revoked'
class UnitKind(StrEnum): CAMPUS='campus'; SECTION='section'; FACULTY='faculty'; DEPARTMENT='department'; PROGRAM='program'
class PeriodKind(StrEnum): ACADEMIC_YEAR='academic_year'; SEMESTER='semester'; TERM='term'

def is_active_institution(state) -> bool:
    return state==InstitutionState.ACTIVE

def is_active_membership(state) -> bool:
    return state==MembershipState.ACTIVE

def corrected_name(value: str, max_length: int) -> str:
    name = value.strip()
    if not 2 <= len(name) <= max_length:
        raise ValueError('campus_invalid_display_name')
    return name

def ensure_current(row_version: int, expected_version: int) -> None:
    if row_version != expected_version:
        raise ValueError('campus_concurrent_modification')

@dataclass(frozen=True,slots=True)
class Institution:
    id:str; slug:str; name:str; legal_name:str; country_code:str; city:str|None; logo_url:str|None; state:InstitutionState; row_version:int; created_by:str; created_at:datetime; updated_at:datetime

    @staticmethod
    def normalize_slug(slug):
        return re.sub(r'[^a-z0-9-]+','-',slug.strip().lower()).strip('-')

    @staticmethod
    def ensure_identity(name,slug):
        if len(name.strip())<2 or len(slug)<2:raise ValueError('campus_invalid_institution')

    @staticmethod
    def ensure_slug_free(institution_with_same_slug):
        if institution_with_same_slug:raise ValueError('campus_slug_exists')

    def update(self,expected_version,changes,now):
        """Only the public identity and the state can change, under optimistic locking."""
        if self.row_version!=expected_version:raise ValueError('campus_concurrent_modification')
        allowed={k:v for k,v in changes.items() if k in {'name','legal_name','city','logo_url','state'} and v is not None}
        if 'name' in allowed:
            allowed['name'] = corrected_name(allowed['name'], 240)
        if 'legal_name' in allowed:
            allowed['legal_name'] = allowed['legal_name'].strip()
            if len(allowed['legal_name']) > 240:
                raise ValueError('campus_invalid_legal_name')
        if 'city' in allowed:
            allowed['city'] = allowed['city'].strip()
            if len(allowed['city']) > 120:
                raise ValueError('campus_invalid_city')
        return replace(self,**allowed,row_version=self.row_version+1,updated_at=now)
@dataclass(frozen=True,slots=True)
class AcademicUnit:
    id:str; institution_id:str; kind:UnitKind; name:str; code:str; parent_id:str|None; active:bool; row_version:int; created_at:datetime; updated_at:datetime

    def rename(self, name, expected_version, now):
        ensure_current(self.row_version, expected_version)
        return replace(self, name=corrected_name(name,240), row_version=self.row_version+1, updated_at=now)

    def ensure_can_contain(self,kind):
        below={UnitKind.FACULTY,UnitKind.DEPARTMENT,UnitKind.PROGRAM}
        valid={UnitKind.CAMPUS:{UnitKind.SECTION,UnitKind.FACULTY},UnitKind.SECTION:below,UnitKind.FACULTY:{UnitKind.DEPARTMENT,UnitKind.PROGRAM},UnitKind.DEPARTMENT:{UnitKind.PROGRAM},UnitKind.PROGRAM:set()}
        if kind not in valid[self.kind]:raise ValueError('campus_invalid_unit_hierarchy')

    @staticmethod
    def ensure_can_be_root(kind):
        if kind not in {UnitKind.CAMPUS,UnitKind.SECTION,UnitKind.FACULTY,UnitKind.PROGRAM}:raise ValueError('campus_parent_required')

    @staticmethod
    def ensure_identity(name,code):
        if not name.strip() or not code.strip():raise ValueError('campus_unit_identity_required')

    @staticmethod
    def ensure_code_free(unit_with_same_code):
        if unit_with_same_code:raise ValueError('campus_unit_code_exists')
@dataclass(frozen=True,slots=True)
class AcademicPeriod:
    id:str; institution_id:str; kind:PeriodKind; name:str; starts_on:date; ends_on:date; parent_id:str|None; active:bool; row_version:int; created_at:datetime

    def rename(self, name, expected_version):
        ensure_current(self.row_version, expected_version)
        return replace(self, name=corrected_name(name,160), row_version=self.row_version+1)

    @staticmethod
    def ensure_name(name):
        if not name.strip():raise ValueError('campus_period_name_required')

    @staticmethod
    def ensure_valid_dates(starts_on,ends_on):
        if starts_on>=ends_on:raise ValueError('campus_invalid_period_dates')

    def ensure_can_contain(self,kind,starts_on,ends_on):
        valid={PeriodKind.ACADEMIC_YEAR:{PeriodKind.SEMESTER,PeriodKind.TERM},PeriodKind.SEMESTER:{PeriodKind.TERM},PeriodKind.TERM:set()}
        if kind not in valid[self.kind]:raise ValueError('campus_invalid_period_hierarchy')
        if starts_on<self.starts_on or ends_on>self.ends_on:raise ValueError('campus_period_outside_parent')

    @staticmethod
    def ensure_can_be_root(kind):
        if kind!=PeriodKind.ACADEMIC_YEAR:raise ValueError('campus_period_parent_required')
@dataclass(frozen=True,slots=True)
class Membership:
    id:str; institution_id:str; account_id:str; role:CampusRole; state:MembershipState; unit_id:str|None; invited_by:str|None; joined_at:datetime|None; row_version:int; created_at:datetime; updated_at:datetime

    @staticmethod
    def ensure_role_is_scoped(role,unit_id):
        """A faculty administrator always administers a given unit."""
        if role==CampusRole.FACULTY_ADMIN and not unit_id:raise ValueError('campus_faculty_admin_scope_required')
        if role in {CampusRole.CASHIER,CampusRole.FINANCE_OFFICER} and unit_id:raise ValueError('campus_finance_role_institution_scope_required')
        if role==CampusRole.REGISTRAR and unit_id:raise ValueError('campus_registrar_institution_scope_required')

    @staticmethod
    def ensure_not_already_active(existing):
        if existing and is_active_membership(existing.state):raise ValueError('campus_member_already_active')

    @staticmethod
    def ensure_can_become_student(existing):
        if existing and is_active_membership(existing.state) and existing.role!=CampusRole.STUDENT:
            raise ValueError('student_account_has_incompatible_campus_role')

    @staticmethod
    def ensure_active_student(membership):
        if not membership or not is_active_membership(membership.state) or membership.role!=CampusRole.STUDENT:
            raise ValueError('campus_active_student_required')

    def _ensure_version(self,expected_version):
        if self.row_version!=expected_version:raise ValueError('campus_concurrent_modification')

    @property
    def is_student(self):return self.role==CampusRole.STUDENT

    @property
    def is_pending_invitation(self):return self.state==MembershipState.INVITED

    def change_state(self,state,expected_version,now):
        if self.role==CampusRole.OWNER and state!=MembershipState.ACTIVE:raise ValueError('campus_owner_cannot_be_revoked')
        self._ensure_version(expected_version)
        return replace(self,state=state,row_version=self.row_version+1,updated_at=now)

    def change_role(self,role,expected_version,now):
        if self.role==CampusRole.OWNER:raise ValueError('campus_owner_role_immutable')
        self._ensure_version(expected_version)
        self.ensure_role_is_scoped(role,self.unit_id)
        return replace(self,role=role,row_version=self.row_version+1,updated_at=now)
@dataclass(frozen=True,slots=True)
class Cohort:
    id:str; institution_id:str; program_unit_id:str; academic_period_id:str; name:str; level:str; active:bool; row_version:int; created_at:datetime; updated_at:datetime

    def rename(self, name, expected_version, now):
        ensure_current(self.row_version, expected_version)
        return replace(self, name=corrected_name(name,160), row_version=self.row_version+1, updated_at=now)

    @staticmethod
    def ensure_program_unit(unit):
        if not unit or unit.kind!=UnitKind.PROGRAM or not unit.active:raise ValueError('campus_program_required')

    @staticmethod
    def ensure_identity(name,level):
        if not name.strip() or not level.strip():raise ValueError('campus_cohort_identity_required')

    def ensure_active(self):
        if not self.active:raise ValueError('campus_cohort_inactive')
@dataclass(frozen=True,slots=True)
class Enrollment:
    id:str; institution_id:str; cohort_id:str; student_account_id:str; active:bool; created_at:datetime
