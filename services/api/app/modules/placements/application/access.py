"""Who may act as staff of placements."""
from app.modules.campus.application.contracts import MemberRole
from app.modules.placements.application.ports import CampusAccess

STAFF={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ACADEMIC_ADMIN}


def require_staff(campus: CampusAccess, institution_id: str, account_id: str) -> None:
    m=campus.active_member(institution_id, account_id)
    if not m or m.role not in STAFF:raise PermissionError('placement_academic_officer_required')
