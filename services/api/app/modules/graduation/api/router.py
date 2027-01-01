from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.runtime import runtime

router = APIRouter()
Auth = Annotated[AuthContext, Depends(current_auth)]


def answer(action):
    try:
        return action()
    except PermissionError as error:
        raise HTTPException(403, str(error)) from error
    except ValueError as error:
        text = str(error)
        raise HTTPException(409 if text == 'graduation_changed' or 'concurrent' in text else 422, text) from error


class CheckIn(BaseModel):
    cohort_id: str = Field(min_length=1, max_length=64)
    grade: str = Field(max_length=16)
    title: str = Field(max_length=300)
    required_credits: float
    honour_basis: str = Field(default='final_year', max_length=16)
    conferred_on: date


class ConferIn(CheckIn):
    agreed: str = Field(min_length=1, max_length=128)


class CreditsIn(BaseModel):
    cohort_id: str = Field(min_length=1, max_length=64)
    student_ids: list[str] = Field(min_length=1, max_length=2000)
    credits: float
    reason: str = Field(max_length=1000)


class WithdrawIn(BaseModel):
    reason: str = Field(max_length=1000)


def shown(line):
    a = line['award']
    return {'id': a.id, 'register_number': a.register_number, 'name': line['name'], 'matricule': line['matricule'],
            'title': a.title, 'honour': a.honour, 'average': a.average, 'credits': a.credits_earned,
            'conferred_on': a.conferred_on, 'state': a.state, 'withdrawal_reason': a.withdrawal_reason,
            'diploma_id': line['diploma_id']}


@router.get('/institutions/{iid}/cohorts')
def cohorts(iid: str, auth: Auth):
    found = answer(lambda: runtime.graduation_queries.cohorts(auth.account_id, iid))
    return {'usual_credits': runtime.graduation_queries.usual_credits(), 'cohorts': [
        {'id': x['cohort'].id, 'name': x['cohort'].name, 'year': x['year'], 'programme': x['programme'],
         'last_title': x['last_title']} for x in found]}


@router.post('/institutions/{iid}/check')
def check(iid: str, req: CheckIn, auth: Auth):
    """Writes nothing."""
    lines, agreed = answer(lambda: runtime.graduation_queries.check(auth.account_id, iid, **req.model_dump()))
    return {'agreed': agreed, 'lines': [{
        'student_id': x.student_id, 'matricule': x.matricule, 'name': x.name, 'credits': x.credits,
        'recognised': x.recognised, 'missing': x.missing, 'average': x.average, 'honour': x.honour,
        'problem': x.problem} for x in lines]}


@router.post('/institutions/{iid}/credits')
def recognise(iid: str, req: CreditsIn, auth: Auth):
    return {'recognised': answer(lambda: runtime.graduation_commands.recognise(auth.account_id, iid, **req.model_dump()))}


@router.post('/institutions/{iid}/awards')
def confer(iid: str, req: ConferIn, auth: Auth):
    return {'conferred': len(answer(lambda: runtime.graduation_commands.confer(auth.account_id, iid, **req.model_dump())))}


@router.get('/institutions/{iid}/awards')
def register(iid: str, auth: Auth):
    return [shown(x) for x in answer(lambda: runtime.graduation_queries.register(auth.account_id, iid))]


@router.get('/institutions/{iid}/mine')
def mine(iid: str, auth: Auth):
    return [shown(x) for x in answer(lambda: runtime.graduation_queries.mine(auth.account_id, iid))]


@router.post('/institutions/{iid}/awards/{aid}/withdraw')
def withdraw(iid: str, aid: str, req: WithdrawIn, auth: Auth):
    return {'state': answer(lambda: runtime.graduation_commands.withdraw(auth.account_id, iid, aid, req.reason)).state}
