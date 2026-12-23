"""Read-only queries that Campus offers to the other contexts."""
from __future__ import annotations

from app.modules.campus.application.contracts import ActiveMember, CohortRef, MemberRole
from app.modules.campus.domain.model import InstitutionState, MembershipState


class CampusAccessQueries:
    def __init__(self, repository):
        self.repository = repository

    def active_member(self, institution_id: str, account_id: str) -> ActiveMember | None:
        membership = self.repository.membership(institution_id, account_id)
        if not membership or membership.state != MembershipState.ACTIVE:
            return None
        return ActiveMember(account_id, MemberRole(membership.role.value), getattr(membership, "unit_id", None))

    def enrolled_cohort_ids(self, institution_id: str, student_id: str) -> frozenset[str]:
        enrollments = self.repository.enrollments_for_student(institution_id, student_id)
        return frozenset(e.cohort_id for e in enrollments if e.active)

    def cohort_student_ids(self, cohort_id: str) -> tuple[str, ...]:
        enrollments = self.repository.enrollments_for_cohort(cohort_id)
        return tuple(e.student_account_id for e in enrollments if e.active)

    def is_institution_active(self, institution_id: str) -> bool:
        institution = self.repository.institution(institution_id)
        return bool(institution) and institution.state.value == InstitutionState.ACTIVE.value

    def cohort(self, institution_id: str, cohort_id: str) -> CohortRef | None:
        cohort = self.repository.cohort(institution_id, cohort_id)
        return CohortRef(cohort_id, cohort.program_unit_id) if cohort else None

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
