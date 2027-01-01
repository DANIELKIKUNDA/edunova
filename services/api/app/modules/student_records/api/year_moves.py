from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.runtime import runtime

router = APIRouter()


class MoveIn(BaseModel):
    origin_id: str = Field(min_length=1, max_length=64)
    upper_id: str | None = Field(default=None, max_length=64)
    same_id: str | None = Field(default=None, max_length=64)


class ApplyIn(MoveIn):
    agreed: str = Field(min_length=1, max_length=128)


def answer(action):
    try:
        return action()
    except PermissionError as error:
        raise HTTPException(403, str(error)) from error
    except ValueError as error:
        conflict = str(error) == 'year_move_changed' or 'concurrent' in str(error)
        raise HTTPException(409 if conflict else 422, str(error)) from error


@router.get('/institutions/{iid}/year-moves/cohorts')
def cohorts(iid: str, auth: AuthContext = Depends(current_auth)):
    return [{'id': c.id, 'name': c.name, 'level': c.level, 'program_unit_id': c.program_unit_id, 'year': year,
             'starts_on': c.starts_on.isoformat(), 'has_programme': c.curriculum_id is not None}
            for c, year in answer(lambda: runtime.year_move_queries.cohorts(auth.account_id, iid))]


@router.post('/institutions/{iid}/year-moves/check')
def check(iid: str, req: MoveIn, auth: AuthContext = Depends(current_auth)):
    """Writes nothing."""
    lines, agreed = answer(lambda: runtime.year_move_queries.check(
        auth.account_id, iid, req.origin_id, req.upper_id, req.same_id))
    return {'agreed': agreed, 'lines': [{
        'student_id': x.student_id, 'matricule': x.matricule, 'name': x.name, 'move': x.move, 'sessions': x.sessions,
        'destination': x.destination.name if x.destination else None, 'problem': x.problem} for x in lines]}


@router.post('/institutions/{iid}/year-moves')
def apply(iid: str, req: ApplyIn, auth: AuthContext = Depends(current_auth)):
    return {'moved': len(answer(lambda: runtime.year_move_commands.apply(
        auth.account_id, iid, req.origin_id, req.upper_id, req.same_id, req.agreed)))}
