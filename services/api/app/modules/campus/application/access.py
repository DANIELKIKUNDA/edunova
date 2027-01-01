"""Read-only queries that Campus offers to the other contexts."""
from __future__ import annotations

from app.modules.access_control.application.contracts import default_rights
from app.modules.campus.application.contracts import (
    ActiveMember, CohortLine, CohortRef, InstitutionProfile, MemberRole, MemberStatus,
    NamedRef, PublicInstitution,
    PeriodRef, PeriodType, UnitRef, UnitType,
)
from app.modules.campus.domain.model import is_active_institution, is_active_membership


class CampusAccessQueries:
    def __init__(self, repository, rights_source=None):
        self.repository = repository
        self.rights_source = rights_source

    def _member(self, institution_id, account_id, membership) -> ActiveMember:
        role, unit_id = MemberRole(membership.role.value), getattr(membership, "unit_id", None)

        def rights():
            if self.rights_source:
                return self.rights_source.rights_of(institution_id, account_id)
            return default_rights(role.value, self.unit_subtree_ids(institution_id, unit_id) if unit_id else None)

        return ActiveMember(account_id, role, unit_id, rights)

    def active_member(self, institution_id: str, account_id: str) -> ActiveMember | None:
        membership = self.repository.membership(institution_id, account_id)
        if not membership or not is_active_membership(membership.state):
            return None
        return self._member(institution_id, account_id, membership)

    def enrolled_cohort_ids(self, institution_id: str, student_id: str) -> frozenset[str]:
        enrollments = self.repository.enrollments_for_student(institution_id, student_id)
        return frozenset(e.cohort_id for e in enrollments if e.active)

    def cohort_student_ids(self, cohort_id: str, *, institution_id: str | None = None) -> tuple[str, ...]:
        """Pass institution_id to keep only the enrollments of that tenant."""
        enrollments = self.repository.enrollments_for_cohort(cohort_id)
        return tuple(
            e.student_account_id for e in enrollments
            if e.active and (institution_id is None or e.institution_id == institution_id)
        )

    def students_by_cohort(self, institution_id: str, cohort_ids) -> dict[str, frozenset[str]]:
        found: dict[str, set[str]] = {}
        for enrollment in self.repository.enrollments_for_cohorts(institution_id, cohort_ids):
            if enrollment.active:
                found.setdefault(enrollment.cohort_id, set()).add(enrollment.student_account_id)
        return {cohort: frozenset(students) for cohort, students in found.items()}

    def is_institution_active(self, institution_id: str) -> bool:
        institution = self.repository.institution(institution_id)
        if not institution:
            return False
        return is_active_institution(getattr(institution.state, "value", institution.state))

    def institution_exists(self, institution_id: str) -> bool:
        return bool(self.repository.institution(institution_id))

    def institution_name(self, institution_id: str) -> str | None:
        institution = self.repository.institution(institution_id)
        return institution.name if institution else None

    def member_status(self, institution_id: str, account_id: str) -> MemberStatus | None:
        membership = self.repository.membership(institution_id, account_id)
        return MemberStatus(membership.state.value) if membership else None

    def active_student_count(self, institution_id: str) -> int:
        return self.repository.overview(institution_id)["students_active"]

    def cohort(self, institution_id: str, cohort_id: str) -> CohortRef | None:
        cohort = self.repository.cohort(institution_id, cohort_id)
        if not cohort:
            return None
        return CohortRef(cohort_id, cohort.program_unit_id,
                         getattr(cohort, "academic_period_id", None), getattr(cohort, "active", None))

    def active_cohorts(self, institution_id: str) -> tuple[CohortLine, ...]:
        return tuple(CohortLine(c.id, c.name, c.level, c.program_unit_id, c.academic_period_id)
                     for c in self.repository.list_cohorts(institution_id) if c.active)

    def period_exists(self, institution_id: str, period_id: str) -> bool:
        return bool(self.repository.period(institution_id, period_id))

    def unit_subtree_ids(self, institution_id: str, root_id: str | None) -> frozenset[str]:
        """A unit and every unit below it; empty without a root."""
        if not root_id:
            return frozenset()
        children: dict[str | None, list[str]] = {}
        for unit in self.repository.list_units(institution_id):
            children.setdefault(unit.parent_id, []).append(unit.id)
        seen, stack = {root_id}, [root_id]
        while stack:
            for child in children.get(stack.pop(), []):
                if child not in seen:
                    seen.add(child)
                    stack.append(child)
        return frozenset(seen)

    def unit(self, institution_id: str, unit_id: str) -> UnitRef | None:
        unit = self.repository.unit(institution_id, unit_id)
        if not unit:
            return None
        return UnitRef(unit_id, UnitType(unit.kind.value), getattr(unit, "active", True),
                       getattr(unit, "parent_id", None))

    def period(self, institution_id: str, period_id: str) -> PeriodRef | None:
        period = self.repository.period(institution_id, period_id)
        if not period:
            return None
        return PeriodRef(getattr(period, "id", period_id), PeriodType(period.kind.value),
                         getattr(period, "active", True), getattr(period, "parent_id", None),
                         getattr(period, "starts_on", None), getattr(period, "ends_on", None))

    def institution_profile(self, institution_id: str) -> InstitutionProfile | None:
        institution = self.repository.institution(institution_id)
        if not institution:
            return None
        return InstitutionProfile(institution.name, institution.legal_name, institution.country_code)

    def active_members(self, institution_id: str) -> tuple[ActiveMember, ...]:
        return tuple(
            self._member(institution_id, m.account_id, m)
            for m in self.repository.list_members(institution_id)
            if is_active_membership(m.state)
        )

    def public_institution(self, institution_id: str) -> PublicInstitution | None:
        return self._public(self.repository.institution(institution_id))

    def public_institution_by_slug(self, slug: str) -> PublicInstitution | None:
        return self._public(self.repository.institution_by_slug(slug))

    def unit_label(self, institution_id: str, unit_id: str) -> NamedRef | None:
        unit = self.repository.unit(institution_id, unit_id)
        return NamedRef(unit.id, unit.code, unit.name) if unit else None

    def cohort_label(self, institution_id: str, cohort_id: str) -> NamedRef | None:
        cohort = self.repository.cohort(institution_id, cohort_id)
        return NamedRef(cohort.id, cohort.level, cohort.name) if cohort else None

    def is_open_period(self, institution_id: str, period_id: str, today) -> bool:
        """Active and not over yet; a year that starts soon counts."""
        period = self.repository.period(institution_id, period_id)
        return bool(period and period.active and period.ends_on >= today)

    def open_year_ids(self, institution_id: str, today) -> frozenset[str]:
        """The academic years a student can be registered for now."""
        return frozenset(p.id for p in self.repository.list_periods(institution_id)
                         if p.active and p.kind == PeriodType.ACADEMIC_YEAR and p.ends_on >= today)

    def previous_year_id(self, institution_id: str, today) -> str | None:
        """The academic year before the ones open now, for a comparison."""
        years = [p for p in self.repository.list_periods(institution_id) if p.kind == PeriodType.ACADEMIC_YEAR]
        opened = [p.starts_on for p in years if p.active and p.ends_on >= today]
        before = [p for p in years if p.ends_on < today and (not opened or p.starts_on < min(opened))]
        return max(before, key=lambda p: p.ends_on).id if before else None

    def current_period_ids(self, institution_id: str, since) -> frozenset[str]:
        """Years and semesters still running at that date."""
        return frozenset(p.id for p in self.repository.list_periods(institution_id) if p.active and p.ends_on >= since)

    def cohort_programmes(self, institution_id: str) -> dict[str, str]:
        return {c.id: c.program_unit_id for c in self.repository.list_cohorts(institution_id)}

    def cohort_names(self, institution_id: str) -> dict[str, str]:
        return {c.id: c.name for c in self.repository.list_cohorts(institution_id)}

    def period_label(self, institution_id: str, period_id: str) -> NamedRef | None:
        period = self.repository.period(institution_id, period_id)
        return NamedRef(period.id, getattr(period, "code", None), period.name) if period else None

    @staticmethod
    def _public(institution) -> PublicInstitution | None:
        if not institution:
            return None
        return PublicInstitution(
            institution.id, institution.slug, institution.name, institution.city,
            institution.country_code, institution.logo_url,
            is_active_institution(institution.state),
        )
