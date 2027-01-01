from dataclasses import asdict
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.runtime import runtime

router = APIRouter()


def answer(action):
    try:
        return action()
    except PermissionError as error:
        raise HTTPException(403, str(error)) from error
    except ValueError as error:
        text = str(error)
        raise HTTPException(409 if 'concurrent' in text or text == 'resit_session_exists' else 422, text) from error


class OpenIn(BaseModel):
    jury_session_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=160)
    kept_mark: str = Field(default='best', max_length=16)


class PlanIn(BaseModel):
    expected_version: int
    starts_at: datetime
    room: str | None = Field(default=None, max_length=160)


class MarkIn(BaseModel):
    expected_version: int
    obtained: float | None = None
    absent: bool = False


class PublishIn(BaseModel):
    expected_version: int


@router.post('/institutions/{iid}/sessions')
def open_session(iid: str, req: OpenIn, auth: AuthContext = Depends(current_auth)):
    return asdict(answer(lambda: runtime.resit_commands.open(
        auth.account_id, iid, req.jury_session_id, req.name, req.kept_mark)))


@router.get('/institutions/{iid}/sessions')
def sessions(iid: str, auth: AuthContext = Depends(current_auth)):
    return [{**x, 'session': asdict(x['session']), 'courses': [{**c, 'course': asdict(c['course'])} for c in x['courses']]}
            for x in answer(lambda: runtime.resit_queries.sessions(auth.account_id, iid))]


@router.get('/institutions/{iid}/courses/{cid}')
def sheet(iid: str, cid: str, auth: AuthContext = Depends(current_auth)):
    x = answer(lambda: runtime.resit_queries.sheet(auth.account_id, iid, cid))
    return {**x, 'session': asdict(x['session']), 'course': asdict(x['course']),
            'lines': [{**line, 'entry': asdict(line['entry'])} for line in x['lines']]}


@router.post('/institutions/{iid}/courses/{cid}/plan')
def plan(iid: str, cid: str, req: PlanIn, auth: AuthContext = Depends(current_auth)):
    return asdict(answer(lambda: runtime.resit_commands.plan(
        auth.account_id, iid, cid, req.expected_version, req.starts_at, req.room)))


@router.put('/institutions/{iid}/courses/{cid}/entries/{eid}')
def mark(iid: str, cid: str, eid: str, req: MarkIn, auth: AuthContext = Depends(current_auth)):
    return asdict(answer(lambda: runtime.resit_commands.mark(
        auth.account_id, iid, cid, eid, req.expected_version, req.obtained, req.absent)))


@router.post('/institutions/{iid}/courses/{cid}/publish')
def publish(iid: str, cid: str, req: PublishIn, auth: AuthContext = Depends(current_auth)):
    return asdict(answer(lambda: runtime.resit_commands.publish(auth.account_id, iid, cid, req.expected_version)))


@router.get('/institutions/{iid}/mine')
def mine(iid: str, auth: AuthContext = Depends(current_auth)):
    """A mark entered but not published is never sent to the student."""
    x = answer(lambda: runtime.resit_queries.mine(auth.account_id, iid))
    return {'owed': [asdict(o) for o in x['owed']], 'resits': [{
        'session': r['session'].name, 'kept_mark': r['session'].kept_mark.value, 'title': r['course'].title,
        'starts_at': r['course'].starts_at, 'room': r['course'].room, 'published': r['course'].is_published,
        'first_mark': r['entry'].first_mark, 'obtained': r['entry'].obtained if r['course'].is_published else None,
        'absent': r['entry'].absent if r['course'].is_published else None, 'retained': r['retained'],
        'passed': r['passed']} for r in x['resits']]}
