from fastapi import APIRouter, Depends, HTTPException, Response

from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.runtime import runtime

router = APIRouter()


def _read(response, query):
    response.headers['Cache-Control'] = 'no-store'
    try:
        return query()
    except PermissionError as error:
        raise HTTPException(403, str(error)) from error


@router.get('/institutions/{iid}/today')
def today(iid: str, response: Response, auth: AuthContext = Depends(current_auth)):
    return _read(response, lambda: runtime.daily_work_queries.today(auth.account_id, iid))


@router.get('/institutions/{iid}/requests')
def requests(iid: str, response: Response, auth: AuthContext = Depends(current_auth)):
    return _read(response, lambda: runtime.daily_work_queries.request_queue(auth.account_id, iid))
