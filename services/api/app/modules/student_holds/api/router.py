from fastapi import APIRouter, Depends, HTTPException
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


class HoldRulesIn(BaseModel):
    blocked: list[str] = Field(max_length=50)
    expected_version: int


@router.get('/institutions/{iid}/rules')
def rules(iid: str, auth: AuthContext = Depends(current_auth)):
    return _call(lambda: runtime.student_hold_queries.settings(auth.account_id, iid))


@router.put('/institutions/{iid}/rules')
def change_rules(iid: str, body: HoldRulesIn, auth: AuthContext = Depends(current_auth)):
    return _call(lambda: runtime.student_hold_commands.change_rules(
        auth.account_id, iid, body.blocked, body.expected_version))
