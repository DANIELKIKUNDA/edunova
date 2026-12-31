"""Who may change a campus, and who may give which role."""
from app.modules.campus.domain.model import CampusRole

WRITE_ROLES = frozenset({CampusRole.OWNER, CampusRole.RECTOR, CampusRole.ADMIN, CampusRole.ACADEMIC_ADMIN})
# Faculty administrators also manage the academic structure, inside their own unit.
STRUCTURE_ROLES = WRITE_ROLES | {CampusRole.FACULTY_ADMIN}
READ_ROLES = frozenset(CampusRole)
MEMBERSHIP_DIRECTORY_ROLES = STRUCTURE_ROLES | {CampusRole.AUDITOR}


def ensure_can_assign_role(actor_role, target_role) -> None:
    """Nobody grants ownership, and nobody grants a role above their own reach."""
    if target_role == CampusRole.OWNER:
        raise PermissionError('campus_role_escalation_forbidden')
    if actor_role == CampusRole.OWNER:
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

def ensure_can_manage_member(actor_role, current_role) -> None:
    """Changing another member must not bypass the grant-role hierarchy."""
    if actor_role == CampusRole.OWNER:
        return  # Membership itself enforces immutable owner restrictions.
    ensure_can_assign_role(actor_role,current_role)
