from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.runtime import runtime

router = APIRouter()


def _call(action):
    try:
        return action()
    except PermissionError as error:
        raise HTTPException(403, str(error)) from error
    except ValueError as error:
        code = str(error)
        raise HTTPException(404 if code.endswith('_not_found') else 409 if 'concurrent' in code else 422, code) from error


class ProfileIn(BaseModel):
    title: str
    permissions: list[str] = Field(max_length=200)


class ProfileChangeIn(ProfileIn):
    expected_version: int


class AssignmentIn(BaseModel):
    account_id: str
    profile_key: str
    unit_id: str | None = None


@router.get('/institutions/{iid}/me')
def mine(iid: str, response: Response, auth: AuthContext = Depends(current_auth)):
    response.headers['Cache-Control'] = 'no-store'
    return _call(lambda: runtime.access_queries.mine(auth.account_id, iid))


@router.get('/institutions/{iid}/settings')
def settings(iid: str, auth: AuthContext = Depends(current_auth)):
    return _call(lambda: runtime.access_queries.settings(auth.account_id, iid))


@router.post('/institutions/{iid}/profiles')
def create_profile(iid: str, body: ProfileIn, auth: AuthContext = Depends(current_auth)):
    return _call(lambda: runtime.access_commands.create_profile(auth.account_id, iid, body.title, body.permissions))


@router.put('/institutions/{iid}/profiles/{key}')
def change_profile(iid: str, key: str, body: ProfileChangeIn, auth: AuthContext = Depends(current_auth)):
    return _call(lambda: runtime.access_commands.change_profile(
        auth.account_id, iid, key, body.title, body.permissions, body.expected_version))


@router.post('/institutions/{iid}/models/{code}')
def apply_model(iid: str, code: str, auth: AuthContext = Depends(current_auth)):
    _call(lambda: runtime.access_commands.apply_model(auth.account_id, iid, code))
    return {'applied': code}


@router.post('/institutions/{iid}/assignments')
def assign(iid: str, body: AssignmentIn, auth: AuthContext = Depends(current_auth)):
    return _call(lambda: runtime.access_commands.assign(
        auth.account_id, iid, body.account_id, body.profile_key, body.unit_id))


@router.delete('/institutions/{iid}/assignments/{assignment_id}')
def unassign(iid: str, assignment_id: str, auth: AuthContext = Depends(current_auth)):
    _call(lambda: runtime.access_commands.unassign(auth.account_id, iid, assignment_id))
    return {'removed': assignment_id}
