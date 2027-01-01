from datetime import date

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
    blocked: dict[str, list[str]] = Field(max_length=20)
    expected_version: int


class HoldIn(BaseModel):
    reason: str
    processes: list[str] = Field(max_length=20)
    expires_on: date | None = None


class ReleaseIn(BaseModel):
    note: str


class WaiverIn(BaseModel):
    reason: str
    processes: list[str] = Field(max_length=20)
    until: date


@router.get('/institutions/{iid}/rules')
def rules(iid: str, auth: AuthContext = Depends(current_auth)):
    return _call(lambda: runtime.student_hold_queries.settings(auth.account_id, iid))


@router.put('/institutions/{iid}/rules')
def change_rules(iid: str, body: HoldRulesIn, auth: AuthContext = Depends(current_auth)):
    return _call(lambda: runtime.student_hold_commands.change_policy(
        auth.account_id, iid, body.blocked, body.expected_version))


@router.get('/institutions/{iid}/students/{sid}')
def of_student(iid: str, sid: str, auth: AuthContext = Depends(current_auth)):
    return _call(lambda: runtime.student_hold_queries.of_student(auth.account_id, iid, sid))


@router.post('/institutions/{iid}/students/{sid}/holds')
def place(iid: str, sid: str, body: HoldIn, auth: AuthContext = Depends(current_auth)):
    return _call(lambda: runtime.student_hold_commands.place(
        auth.account_id, iid, sid, body.reason, body.processes, body.expires_on))


@router.post('/institutions/{iid}/students/{sid}/holds/{hold_id}/release')
def release(iid: str, sid: str, hold_id: str, body: ReleaseIn, auth: AuthContext = Depends(current_auth)):
    return _call(lambda: runtime.student_hold_commands.release(auth.account_id, iid, sid, hold_id, body.note))


@router.post('/institutions/{iid}/students/{sid}/waivers')
def waive(iid: str, sid: str, body: WaiverIn, auth: AuthContext = Depends(current_auth)):
    return _call(lambda: runtime.student_hold_commands.waive(
        auth.account_id, iid, sid, body.processes, body.reason, body.until))
