"""Write side of campus: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional
from dataclasses import replace
from uuid import uuid4
from app.modules.campus.domain.model import *
from app.modules.access_control.application.contracts import Permission as P


class CampusCommands:
    def __init__(self, queries, unit_of_work, repo,now,audit=None):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo;self.now=now;self.audit=audit
    def _audit(self,actor,action,entity_type,entity_id,metadata=None):
        if self.audit:self.audit.write(actor_id=actor,action=action,entity_type=entity_type,entity_id=entity_id,metadata=metadata or {})
    @transactional
    def create_institution(self,actor_id,*,name,slug,legal_name='',country_code='CD',city=None,logo_url=None):
        slug=Institution.normalize_slug(slug)
        Institution.ensure_identity(name,slug)
        Institution.ensure_slug_free(self.repo.institution_by_slug(slug))
        now=self.now();x=Institution(uuid4().hex,slug,name.strip(),legal_name.strip(),country_code.upper(),city,logo_url,InstitutionState.ACTIVE,1,actor_id,now,now)
        self.repo.save_institution(x);m=Membership(uuid4().hex,x.id,actor_id,CampusRole.OWNER,MembershipState.ACTIVE,None,actor_id,now,1,now,now);self.repo.save_membership(m)
        self._audit(actor_id,'campus.institution.created','campus_institution',x.id,{'slug':slug});return x
    @transactional
    def update_institution(self,actor_id,institution_id,expected_version,**changes):
        self.queries.allowed(actor_id,institution_id,P.STRUCTURE_IDENTITY);x=self.repo.institution(institution_id)
        if not x:raise ValueError('campus_institution_not_found')
        y=x.update(expected_version,changes,self.now());self.repo.save_institution(y,expected_version);self._audit(actor_id,'campus.institution.updated','campus_institution',x.id,{'version':y.row_version});return y
    @transactional
    def add_unit(self,actor_id,institution_id,*,kind,name,code,parent_id=None):
        self.queries.allowed(actor_id,institution_id,P.STRUCTURE_UNITS,parent_id);self.queries.ensure_writable(institution_id)
        if parent_id:
            p=self.repo.unit(institution_id,parent_id)
            if not p:raise ValueError('campus_parent_unit_not_found')
            p.ensure_can_contain(kind)
        else:AcademicUnit.ensure_can_be_root(kind)
        AcademicUnit.ensure_identity(name,code)
        AcademicUnit.ensure_code_free(self.repo.unit_by_code(institution_id,code))
        now=self.now();x=AcademicUnit(uuid4().hex,institution_id,kind,name.strip(),code.strip().upper(),parent_id,True,1,now,now);self.repo.save_unit(x);self._audit(actor_id,'campus.unit.created','campus_unit',x.id,{'institution_id':institution_id,'kind':kind.value});return x
    @transactional
    def rename_unit(self, actor_id, institution_id, unit_id, *, name, expected_version):
        self.queries.allowed(actor_id,institution_id,P.STRUCTURE_UNITS_RENAME,unit_id)
        self.queries.ensure_writable(institution_id)
        unit = self.repo.unit(institution_id, unit_id)
        if not unit:
            raise ValueError('campus_unit_not_found')
        changed = unit.rename(name, expected_version, self.now())
        self.repo.save_unit(changed, expected_version)
        self._audit(actor_id, 'campus.unit.renamed', 'campus_unit', unit_id)
        return changed

    @transactional
    def rename_period(self, actor_id, institution_id, period_id, *, name, expected_version):
        self.queries.allowed(actor_id,institution_id,P.STRUCTURE_YEARS_RENAME)
        self.queries.ensure_writable(institution_id)
        period = self.repo.period(institution_id, period_id)
        if not period:
            raise ValueError('campus_period_not_found')
        changed = period.rename(name, expected_version)
        self.repo.save_period(changed, expected_version)
        self._audit(actor_id, 'campus.period.renamed', 'campus_period', period_id)
        return changed

    @transactional
    def rename_cohort(self, actor_id, institution_id, cohort_id, *, name, expected_version):
        self.queries.ensure_writable(institution_id)
        cohort = self.repo.cohort(institution_id, cohort_id)
        if not cohort:
            raise ValueError('campus_cohort_not_found')
        self.queries.allowed(actor_id,institution_id,P.STRUCTURE_COHORTS_RENAME,cohort.program_unit_id)
        changed = cohort.rename(name, expected_version, self.now())
        self.repo.save_cohort(changed, expected_version)
        self._audit(actor_id, 'campus.cohort.renamed', 'campus_cohort', cohort_id)
        return changed

    @transactional
    def add_period(self,actor_id,institution_id,*,kind,name,starts_on,ends_on,parent_id=None):
        self.queries.allowed(actor_id,institution_id,P.STRUCTURE_YEARS);self.queries.ensure_writable(institution_id)
        AcademicPeriod.ensure_name(name)
        AcademicPeriod.ensure_valid_dates(starts_on,ends_on)
        if parent_id:
            p=self.repo.period(institution_id,parent_id)
            if not p:raise ValueError('campus_parent_period_not_found')
            p.ensure_can_contain(kind,starts_on,ends_on)
        else:AcademicPeriod.ensure_can_be_root(kind)
        now=self.now();x=AcademicPeriod(uuid4().hex,institution_id,kind,name.strip(),starts_on,ends_on,parent_id,True,1,now);self.repo.save_period(x);self._audit(actor_id,'campus.period.created','campus_period',x.id);return x
    @transactional
    def invite_member(self,actor_id,institution_id,*,account_id,role,unit_id=None):
        actor=self.queries.holder(actor_id,institution_id,P.MEMBERS_INVITE);self.queries.ensure_writable(institution_id);self.queries.assert_can_assign_role(actor,role);self.queries.allowed(actor_id,institution_id,P.MEMBERS_INVITE,unit_id)
        Membership.ensure_role_is_scoped(role,unit_id)
        if unit_id and not self.repo.unit(institution_id,unit_id):raise ValueError('campus_unit_not_found')
        old=self.repo.membership(institution_id,account_id)
        Membership.ensure_not_already_active(old)
        if old:
            self.queries.assert_can_manage(actor,old.role)
            self.queries.allowed(actor_id,institution_id,P.MEMBERS_INVITE,old.unit_id)
        now=self.now();x=Membership(old.id if old else uuid4().hex,institution_id,account_id,role,MembershipState.INVITED,unit_id,actor_id,None,(old.row_version+1 if old else 1),old.created_at if old else now,now);self.repo.save_membership(x,old.row_version if old else None);self._audit(actor_id,'campus.member.invited','campus_membership',x.id,{'institution_id':institution_id,'role':role.value});return x
    @transactional
    def accept_invitation(self,actor_id,institution_id):
        x=self.repo.membership(institution_id,actor_id)
        if x:Membership.ensure_role_is_scoped(x.role,x.unit_id)
        if not x or not x.is_pending_invitation:raise ValueError('campus_invitation_not_found')
        self.queries.ensure_writable(institution_id)
        now=self.now();y=replace(x,state=MembershipState.ACTIVE,joined_at=now,row_version=x.row_version+1,updated_at=now);self.repo.save_membership(y,x.row_version);self._audit(actor_id,'campus.member.joined','campus_membership',y.id);return y
    @transactional
    def set_member_state(self,actor_id,institution_id,account_id,state,expected_version):
        actor=self.queries.allowed(actor_id,institution_id,P.MEMBERS_STATE);self.queries.ensure_writable(institution_id);x=self.repo.membership(institution_id,account_id)
        if not x:raise ValueError('campus_member_not_found')
        self.queries.assert_can_manage(actor,x.role)
        y=x.change_state(state,expected_version,self.now());self.repo.save_membership(y,x.row_version);self._audit(actor_id,'campus.member.state_changed','campus_membership',y.id,{'state':state.value});return y
    @transactional
    def set_member_role(self,actor_id,institution_id,account_id,role,expected_version):
        actor=self.queries.allowed(actor_id,institution_id,P.MEMBERS_ROLE);self.queries.ensure_writable(institution_id);self.queries.assert_can_assign_role(actor,role);x=self.repo.membership(institution_id,account_id)
        if not x:raise ValueError('campus_member_not_found')
        self.queries.assert_can_manage(actor,x.role)
        y=x.change_role(role,expected_version,self.now());self.repo.save_membership(y,x.row_version);self._audit(actor_id,'campus.member.role_changed','campus_membership',y.id,{'role':role.value});return y
    @transactional
    def create_cohort(self,actor_id,institution_id,*,program_unit_id,academic_period_id,name,level):
        self.queries.allowed(actor_id,institution_id,P.STRUCTURE_COHORTS,program_unit_id);self.queries.ensure_writable(institution_id);u=self.repo.unit(institution_id,program_unit_id);p=self.repo.period(institution_id,academic_period_id)
        Cohort.ensure_program_unit(u)
        Cohort.ensure_identity(name,level)
        if not p or not p.active:raise ValueError('campus_period_not_found')
        now=self.now();x=Cohort(uuid4().hex,institution_id,program_unit_id,academic_period_id,name.strip(),level.strip(),True,1,now,now);self.repo.save_cohort(x);self._audit(actor_id,'campus.cohort.created','campus_cohort',x.id);return x
    @transactional
    def enroll(self,actor_id,institution_id,*,cohort_id,student_account_id):
        self.queries.ensure_writable(institution_id);c=self.repo.cohort(institution_id,cohort_id);m=self.repo.membership(institution_id,student_account_id)
        if not c:raise ValueError('campus_cohort_not_found')
        self.queries.allowed(actor_id,institution_id,P.STRUCTURE_COHORTS_PLACE,c.program_unit_id)
        return self._place(actor_id,institution_id,c,m)

    def place_student(self,actor_id,institution_id,*,cohort_id,student_account_id):
        self.queries.membership(actor_id,institution_id);self.queries.ensure_writable(institution_id);c=self.repo.cohort(institution_id,cohort_id)
        if not c:raise ValueError('campus_cohort_not_found')
        return self._place(actor_id,institution_id,c,self.repo.membership(institution_id,student_account_id))

    def _place(self,actor_id,institution_id,c,m):
        cohort_id=c.id;c.ensure_active()
        Membership.ensure_active_student(m)
        student_account_id=m.account_id
        old=self.repo.enrollment(cohort_id,student_account_id)
        if old and old.active:return old
        x=Enrollment(old.id if old else uuid4().hex,institution_id,cohort_id,student_account_id,True,old.created_at if old else self.now());self.repo.save_enrollment(x);self._audit(actor_id,'campus.student.enrolled','campus_enrollment',x.id);return x


class CampusStudentCommands:
    def __init__(self, queries, campus, now):
        self.queries = queries
        self.campus = campus
        self.now = now

    def ensure_can_admit(self, actor_id: str, institution_id: str, account_id: str) -> None:
        """Refuses before the caller writes anything of its own."""
        self.queries.membership(actor_id, institution_id)
        self.queries.ensure_writable(institution_id)
        membership = self.campus.repo.membership(institution_id, account_id)
        Membership.ensure_can_become_student(membership)

    def admit_student(self, actor_id: str, institution_id: str, *, account_id: str,
                      unit_id: str, cohort_id: str) -> None:
        self.ensure_can_admit(actor_id, institution_id, account_id)
        repo, now = self.campus.repo, self.now()
        membership = repo.membership(institution_id, account_id)
        if not membership:
            repo.save_membership(Membership(
                uuid4().hex, institution_id, account_id, CampusRole.STUDENT, MembershipState.ACTIVE,
                unit_id, actor_id, now, 1, now, now))
        elif not is_active_membership(membership.state):
            updated = replace(membership, role=CampusRole.STUDENT, state=MembershipState.ACTIVE,
                              unit_id=unit_id, joined_at=now,
                              row_version=membership.row_version + 1, updated_at=now)
            repo.save_membership(updated, updated.row_version - 1)
        self.enroll_student(actor_id, institution_id, account_id=account_id, cohort_id=cohort_id)

    def move_student(self, actor_id: str, institution_id: str, *, account_id: str, unit_id: str, cohort_id: str) -> None:
        """A former student comes back, perhaps to another faculty."""
        membership = self.campus.repo.membership(institution_id, account_id)
        if membership and is_active_membership(membership.state):
            moved = replace(membership, unit_id=unit_id, row_version=membership.row_version + 1, updated_at=self.now())
            self.campus.repo.save_membership(moved, membership.row_version)
        self.admit_student(actor_id, institution_id, account_id=account_id, unit_id=unit_id, cohort_id=cohort_id)

    def ensure_can_enroll(self, actor_id: str, institution_id: str, account_id: str) -> None:
        self.queries.membership(actor_id, institution_id)
        self.queries.ensure_writable(institution_id)
        membership = self.campus.repo.membership(institution_id, account_id)
        Membership.ensure_active_student(membership)

    def enroll_student(self, actor_id: str, institution_id: str, *, account_id: str, cohort_id: str) -> None:
        """The records context has already checked that the actor may enrol this student."""
        self.campus.place_student(actor_id, institution_id, cohort_id=cohort_id, student_account_id=account_id)
