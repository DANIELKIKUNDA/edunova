"""Who may act as staff of service desk."""
from app.modules.service_desk.application.ports import CampusAccess
from app.modules.service_desk.domain.policies import STAFF_ROLES as STAFF, is_staff


def require_staff(campus: CampusAccess, institution_id: str, account_id: str) -> None:
    m=campus.active_member(institution_id, account_id)
    if not m or not is_staff(m.role):raise PermissionError('service_desk_staff_required')
