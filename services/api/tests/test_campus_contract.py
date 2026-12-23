from types import SimpleNamespace

from app.modules.campus.application.access import CampusAccessQueries
from app.modules.campus.application.contracts import MemberRole, MemberStatus
from app.modules.campus.domain.model import CampusRole, MembershipState


def test_published_values_stay_aligned_with_campus_domain():
    assert {role.value for role in MemberRole} == {role.value for role in CampusRole}
    assert {status.value for status in MemberStatus} == {state.value for state in MembershipState}


def test_only_active_memberships_are_published():
    for state in MembershipState:
        membership = SimpleNamespace(state=state, role=CampusRole.STUDENT, unit_id=None)
        access = CampusAccessQueries(SimpleNamespace(membership=lambda i, a: membership))
        assert (access.active_member("campus", "account") is not None) == (state == MembershipState.ACTIVE)


def test_cohort_students_can_be_limited_to_one_tenant():
    rows = [SimpleNamespace(student_account_id=n, institution_id=i, active=a)
            for n, i, a in (("a", "one", True), ("b", "two", True), ("c", "one", False))]
    access = CampusAccessQueries(SimpleNamespace(enrollments_for_cohort=lambda c: rows))
    assert access.cohort_student_ids("cohort", institution_id="one") == ("a",)
