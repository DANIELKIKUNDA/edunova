"""Who may act as staff of service desk."""
from app.modules.access_control.application.contracts import Permission
from app.modules.access_control.application.ports import AccessRights
from app.modules.service_desk.domain.policies import ensure_staff


def may_handle(rights: AccessRights, institution_id: str, account_id: str, permission=Permission.REQUESTS_VIEW) -> bool:
    return rights.rights_of(institution_id, account_id).allows(permission)


def require_staff(rights: AccessRights, institution_id: str, account_id: str, permission=Permission.REQUESTS_VIEW) -> None:
    ensure_staff(may_handle(rights, institution_id, account_id, permission))
