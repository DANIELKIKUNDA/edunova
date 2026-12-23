from app.modules.campus.application.contracts import MemberRole

JURY_ROLES={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ACADEMIC_ADMIN}


def require_officer(campus, institution_id, account_id):
    member = campus.active_member(institution_id, account_id)
    if not member or member.role not in JURY_ROLES:
        raise PermissionError("jury_authorized_academic_officer_required")


def require_session(repo, institution_id, session_id):
    session = repo.get(institution_id, session_id)
    if not session:
        raise ValueError("jury_session_not_found")
    return session
