"""Who may act as staff of placements, for the students of their units."""
from app.modules.access_control.application.contracts import may
from app.modules.placements.application.ports import CampusAccess
from app.modules.placements.domain.policies import ensure_academic_officer


def require_right(campus: CampusAccess, institution_id: str, account_id: str, permission, student) -> None:
    member = campus.active_member(institution_id, account_id)
    ensure_academic_officer(member and may(member, permission, getattr(student, 'program_unit_id', None)))
