"""Who may act as staff of service desk."""
from app.modules.campus.application.contracts import MemberRole
from app.modules.service_desk.application.ports import CampusAccess

STAFF={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN,MemberRole.ACADEMIC_ADMIN,MemberRole.FACULTY_ADMIN}


def require_staff(campus: CampusAccess, institution_id: str, account_id: str) -> None:
    m=campus.active_member(institution_id, account_id)
    if not m or m.role not in STAFF:raise PermissionError('service_desk_staff_required')
