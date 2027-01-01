from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile

from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.runtime import runtime
from app.shared.domain.spreadsheets import MAX_BYTES

router = APIRouter()
EXCEL = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
READ_AT_MOST = MAX_BYTES + 1


def answer(action):
    try:
        return action()
    except PermissionError as error:
        raise HTTPException(403, str(error)) from error
    except ValueError as error:
        conflict = str(error) in {'marks_list_changed', 'gradebook_concurrent_modification'}
        raise HTTPException(409 if conflict else 422, str(error)) from error


def entry(x):
    return {'number': x.number, 'name': x.name, 'matricule': x.matricule, 'component': x.component, 'mark': x.written,
            'before': x.before, 'lowered': x.lowered, 'state': x.state.value, 'problem': x.problem}


@router.get('/institutions/{iid}/gradebooks/{gid}/marks-lists/sheet')
def sheet(iid: str, gid: str, auth: AuthContext = Depends(current_auth)):
    return Response(answer(lambda: runtime.marks_list_queries.sheet(auth.account_id, iid, gid)), media_type=EXCEL,
                    headers={'Cache-Control': 'no-store'})


@router.post('/institutions/{iid}/gradebooks/{gid}/marks-lists/check')
def check(iid: str, gid: str, file: UploadFile = File(...), component_id: str | None = Form(None),
          auth: AuthContext = Depends(current_auth)):
    """Writes nothing."""
    content = file.file.read(READ_AT_MOST)
    listed, agreed = answer(lambda: runtime.marks_list_queries.check(
        auth.account_id, iid, gid, file.filename or '', content, component_id or None))
    return {'agreed': agreed, 'entries': [entry(x) for x in listed.entries], 'components': listed.components,
            'unused': listed.unused, 'without_mark': listed.without_mark}


@router.post('/institutions/{iid}/gradebooks/{gid}/marks-lists')
def record(iid: str, gid: str, file: UploadFile = File(...), agreed: str = Form(...),
           component_id: str | None = Form(None), leave_out_wrong: bool = Form(False),
           auth: AuthContext = Depends(current_auth)):
    content = file.file.read(READ_AT_MOST)
    return {'recorded': answer(lambda: runtime.marks_list_commands.record(
        auth.account_id, iid, gid, file.filename or '', content, component_id or None, agreed, leave_out_wrong))}
