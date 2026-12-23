"""Commands that Campus accepts from the other contexts."""
from __future__ import annotations

from dataclasses import replace
from uuid import uuid4

from app.modules.campus.domain.model import CampusRole, Membership, MembershipState


class CampusStudentCommands:
    def __init__(self, campus, now):
        self.campus = campus
        self.now = now

    def ensure_can_admit(self, actor_id: str, institution_id: str, account_id: str) -> None:
        """Refuses before the caller writes anything of its own."""
        self.campus.membership(actor_id, institution_id)
        self.campus._ensure_writable(institution_id)
        membership = self.campus.repo.membership(institution_id, account_id)
        if membership and membership.state == MembershipState.ACTIVE and membership.role != CampusRole.STUDENT:
            raise ValueError("student_account_has_incompatible_campus_role")

    def admit_student(self, actor_id: str, institution_id: str, *, account_id: str,
                      unit_id: str, cohort_id: str) -> None:
        self.ensure_can_admit(actor_id, institution_id, account_id)
        repo, now = self.campus.repo, self.now()
        membership = repo.membership(institution_id, account_id)
        if not membership:
            repo.save_membership(Membership(
                uuid4().hex, institution_id, account_id, CampusRole.STUDENT, MembershipState.ACTIVE,
                unit_id, actor_id, now, 1, now, now))
        elif membership.state != MembershipState.ACTIVE:
            updated = replace(membership, role=CampusRole.STUDENT, state=MembershipState.ACTIVE,
                              unit_id=unit_id, joined_at=now,
                              row_version=membership.row_version + 1, updated_at=now)
            repo.save_membership(updated, updated.row_version - 1)
        self.enroll_student(actor_id, institution_id, account_id=account_id, cohort_id=cohort_id)

    def ensure_can_enroll(self, actor_id: str, institution_id: str, account_id: str) -> None:
        self.campus.membership(actor_id, institution_id)
        self.campus._ensure_writable(institution_id)
        membership = self.campus.repo.membership(institution_id, account_id)
        if not membership or membership.state != MembershipState.ACTIVE or membership.role != CampusRole.STUDENT:
            raise ValueError("campus_active_student_required")

    def enroll_student(self, actor_id: str, institution_id: str, *, account_id: str, cohort_id: str) -> None:
        self.campus.enroll(actor_id, institution_id, cohort_id=cohort_id, student_account_id=account_id)
