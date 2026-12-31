"""Who may change a campus, and who may give which role."""
from app.modules.campus.domain.model import CampusRole

def ensure_granted(allowed) -> None:
    if not allowed:
        raise PermissionError('campus_role_forbidden')


def ensure_in_reach(allowed) -> None:
    if not allowed:
        raise PermissionError('campus_scope_forbidden')


def ensure_can_assign_role(actor_role, target_role, held=frozenset(), given=None) -> None:
    """Nobody grants ownership, nor a role above their own reach.

    Reach is the usual hierarchy, or holding strictly more than the role gives here.
    """
    if target_role == CampusRole.OWNER:
        raise PermissionError('campus_role_escalation_forbidden')
    if actor_role == CampusRole.OWNER or (given is not None and given < held):
        return
    if actor_role == CampusRole.RECTOR and target_role not in {CampusRole.RECTOR, CampusRole.OWNER}:
        return
    if actor_role == CampusRole.ADMIN and target_role in {CampusRole.CASHIER, CampusRole.FINANCE_OFFICER}:
        return
    if actor_role in {CampusRole.ADMIN, CampusRole.ACADEMIC_ADMIN} and target_role in {
            CampusRole.FACULTY_ADMIN, CampusRole.TEACHER, CampusRole.STUDENT, CampusRole.AUDITOR,
            CampusRole.REGISTRAR}:
        return
    if actor_role == CampusRole.FACULTY_ADMIN and target_role in {CampusRole.TEACHER, CampusRole.STUDENT}:
        return
    raise PermissionError('campus_role_escalation_forbidden')


def is_limited_to_own_units(role) -> bool:
    """A faculty administrator only acts inside the unit they manage."""
    return role == CampusRole.FACULTY_ADMIN

def ensure_can_manage_member(actor_role, current_role, held=frozenset(), given=None) -> None:
    """Changing another member must not bypass the grant-role hierarchy."""
    if actor_role == CampusRole.OWNER:
        return  # Membership itself enforces immutable owner restrictions.
    ensure_can_assign_role(actor_role, current_role, held, given)
