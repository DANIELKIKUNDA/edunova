from fastapi import APIRouter, Depends, HTTPException, Response

from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.runtime import runtime

router = APIRouter()


def _read(response, query):
    """Personal files are never kept by a browser or a proxy."""
    response.headers['Cache-Control'] = 'no-store'
    try:
        return query()
    except PermissionError as error:
        raise HTTPException(403, str(error)) from error
    except ValueError as error:
        raise HTTPException(404 if str(error).endswith('_not_found') else 422, str(error)) from error


@router.get('/institutions/{iid}/students')
def search(iid: str, q: str, response: Response, auth: AuthContext = Depends(current_auth)):
    return _read(response, lambda: runtime.student_overview_queries.search(auth.account_id, iid, q))


@router.get('/institutions/{iid}/students/me')
def mine(iid: str, response: Response, auth: AuthContext = Depends(current_auth)):
    return _read(response, lambda: runtime.student_overview_queries.my_overview(auth.account_id, iid))


@router.get('/institutions/{iid}/students/{sid}')
def overview(iid: str, sid: str, response: Response, auth: AuthContext = Depends(current_auth)):
    return _read(response, lambda: runtime.student_overview_queries.overview(auth.account_id, iid, sid))
