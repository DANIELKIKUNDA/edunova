"""Who may work on a jury session: a right held for the programme of its cohort."""
from app.modules.access_control.application.contracts import Permission as P, may, may_somewhere
from app.modules.jury.domain.policies import ensure_jury_right


def _unit(campus, institution_id, cohort_id):
    def find():
        cohort = campus.cohort(institution_id, cohort_id)
        return cohort.program_unit_id if cohort else None
    return find


def holds(campus, institution_id, member, permission, cohort_id=None):
    if not member:
        return False
    if cohort_id is None:
        return may_somewhere(member, permission)
    return may(member, permission, _unit(campus, institution_id, cohort_id))


def require_right(campus, institution_id, account_id, permission, cohort_id=None):
    member = campus.active_member(institution_id, account_id)
    ensure_jury_right(holds(campus, institution_id, member, permission, cohort_id))


def may_sit(campus, institution_id, member, cohort_id):
    """Sitting on a jury is a right like any other."""
    return holds(campus, institution_id, member, P.JURY_VOTE, cohort_id)


def require_session(repo, institution_id, session_id):
    session = repo.get(institution_id, session_id)
    if not session:
        raise ValueError("jury_session_not_found")
    return session
