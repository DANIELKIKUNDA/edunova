"""Who may act as staff of research."""
from app.modules.research.application.ports import CampusAccess
from app.modules.research.domain.policies import is_staff


def require_staff(campus: CampusAccess, institution_id: str, account_id: str) -> None:
    m=campus.active_member(institution_id, account_id)
    if not m or not is_staff(m.role):raise PermissionError('research_academic_officer_required')
