from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.modules.campus.domain.model import CampusRole
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.runtime import runtime
from app.shared.security.rate_limit import RateLimitExceeded

router = APIRouter()


class InvitePeopleIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    contacts: list[str] = Field(min_length=1, max_length=200)
    role: CampusRole
    unit_id: str | None = None


class CancelIn(BaseModel):
    expected_version: int = Field(ge=1)


class CodeIn(BaseModel):
    """Sent in the body: an address ends up in logs and histories."""
    code: str = Field(min_length=8, max_length=40)


def answer(action):
    try:
        return action()
    except PermissionError as error:
        raise HTTPException(403, str(error)) from error
    except ValueError as error:
        conflict = any(word in str(error) for word in ('concurrent', 'already', 'closed', 'expired'))
        raise HTTPException(409 if conflict else 404 if 'invitation_not_found' in str(error) else 422, str(error)) from error


def guarded(auth):
    """A code cannot be found by trying."""
    try:
        runtime.rate_limiter.check(key=f'invitation-code:{auth.account_id}', limit=20, window_seconds=900)
    except RateLimitExceeded as error:
        raise HTTPException(429, 'too_many_attempts') from error


def invitation(x):
    return {'id': x.id, 'contact': x.contact, 'role': x.role.value, 'unit_id': x.unit_id, 'state': x.state.value,
            'expires_at': x.expires_at.isoformat(), 'row_version': x.row_version}


@router.post('/institutions/{iid}/invitations')
def invite(iid: str, req: InvitePeopleIn, auth: AuthContext = Depends(current_auth)):
    sent = answer(lambda: runtime.invitation_commands.invite(auth.account_id, iid, **req.model_dump()))
    return [{**invitation(x), 'code': code} for x, code in sent]


@router.get('/institutions/{iid}/invitations')
def pending(iid: str, auth: AuthContext = Depends(current_auth)):
    found = answer(lambda: runtime.invitation_queries.pending(auth.account_id, iid))
    return [{**invitation(x), 'expired': expired} for x, expired in found]


@router.post('/institutions/{iid}/invitations/{invitation_id}/cancel')
def cancel(iid: str, invitation_id: str, req: CancelIn, auth: AuthContext = Depends(current_auth)):
    return invitation(answer(lambda: runtime.invitation_commands.cancel(
        auth.account_id, iid, invitation_id, req.expected_version)))


@router.post('/invitations/preview')
def preview(req: CodeIn, auth: AuthContext = Depends(current_auth)):
    guarded(auth)
    institution, x, contact, mine = answer(lambda: runtime.invitation_queries.preview(auth.account_id, req.code))
    return {'institution': institution.name, 'role': x.role.value, 'contact': contact, 'for_me': mine}


@router.post('/invitations/accept')
def accept(req: CodeIn, auth: AuthContext = Depends(current_auth)):
    guarded(auth)
    institution, member = answer(lambda: runtime.invitation_commands.accept(auth.account_id, req.code))
    return {'institution_id': institution.id, 'institution': institution.name, 'role': member.role.value}
