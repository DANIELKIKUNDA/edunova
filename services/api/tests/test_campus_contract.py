from app.modules.campus.application.contracts import MemberRole
from app.modules.campus.domain.model import CampusRole


def test_published_roles_stay_aligned_with_campus_domain():
    assert {role.value for role in MemberRole} == {role.value for role in CampusRole}
