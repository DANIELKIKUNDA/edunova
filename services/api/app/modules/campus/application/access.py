"""Read-only queries that Campus offers to the other contexts."""
from __future__ import annotations

from app.modules.campus.application.contracts import ActiveMember, MemberRole
from app.modules.campus.domain.model import MembershipState


class CampusAccessQueries:
    def __init__(self, repository):
        self.repository = repository

    def active_member(self, institution_id: str, account_id: str) -> ActiveMember | None:
        membership = self.repository.membership(institution_id, account_id)
        if not membership or membership.state != MembershipState.ACTIVE:
            return None
        return ActiveMember(membership.account_id, MemberRole(membership.role.value))

    def enrolled_cohort_ids(self, institution_id: str, student_id: str) -> frozenset[str]:
        enrollments = self.repository.enrollments_for_student(institution_id, student_id)
        return frozenset(e.cohort_id for e in enrollments if e.active)

    def cohort_student_ids(self, cohort_id: str) -> tuple[str, ...]:
        enrollments = self.repository.enrollments_for_cohort(cohort_id)
        return tuple(e.student_account_id for e in enrollments if e.active)
