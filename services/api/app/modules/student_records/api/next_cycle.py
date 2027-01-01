from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.modules.student_records.api.year_moves import answer
from app.runtime import runtime

router = APIRouter()
Auth = Annotated[AuthContext, Depends(current_auth)]


class EnterIn(BaseModel):
    cohort_id: str = Field(min_length=1, max_length=64)
    student_ids: list[str] = Field(min_length=1, max_length=2000)


@router.get('/institutions/{iid}/next-cycle')
def overview(iid: str, auth: Auth):
    queries = runtime.next_cycle_queries
    places = answer(lambda: queries.entrances(auth.account_id, iid))
    graduates = answer(lambda: queries.graduates(auth.account_id, iid))
    return {'entrances': [{'id': p.id, 'name': p.name, 'year': year, 'programme': programme}
                          for p, year, programme in places],
            'graduates': [{'id': s.id, 'name': f'{s.family_name} {s.given_names}'.strip(), 'matricule': s.matricule,
                           'title': d.title, 'honour': d.honour, 'conferred_on': d.conferred_on} for s, d in graduates]}


@router.post('/institutions/{iid}/next-cycle')
def enter(iid: str, req: EnterIn, auth: Auth):
    entered, held = answer(lambda: runtime.next_cycle_commands.enter(auth.account_id, iid, req.cohort_id, req.student_ids))
    return {'entered': len(entered), 'held': [f'{s.family_name} {s.given_names}'.strip() for s in held]}
