"""Who may act as staff of placements."""
from app.modules.placements.application.ports import CampusAccess
from app.modules.placements.domain.policies import is_staff


def require_staff(campus: CampusAccess, institution_id: str, account_id: str) -> None:
    m=campus.active_member(institution_id, account_id)
    if not m or not is_staff(m.role):raise PermissionError('placement_academic_officer_required')
