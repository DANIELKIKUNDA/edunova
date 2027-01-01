from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.modules.student_records.domain.student_lists import MAX_BYTES
from app.runtime import runtime

router = APIRouter()
EXCEL = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
READ_AT_MOST = MAX_BYTES + 1
PRIVATE = {'Cache-Control': 'no-store'}


class CohortIn(BaseModel):
    cohort_id: str = Field(min_length=1, max_length=64)


def answer(action):
    try:
        return action()
    except PermissionError as error:
        raise HTTPException(403, str(error)) from error
    except ValueError as error:
        raise HTTPException(409 if str(error) == 'student_list_changed' else 422, str(error)) from error


def line(x):
    return {'number': x.number, 'family_name': x.person.family_name, 'given_names': x.person.given_names,
            'matricule': x.matricule or x.person.matricule, 'promotion': x.place.name if x.place else x.cohort,
            'state': x.state.value, 'problems': x.problems}


@router.get('/institutions/{iid}/student-lists/template')
def template(iid: str, auth: AuthContext = Depends(current_auth)):
    return Response(answer(lambda: runtime.student_list_queries.template(auth.account_id, iid)), media_type=EXCEL)


@router.post('/institutions/{iid}/student-lists/check')
def check(iid: str, file: UploadFile = File(...), cohort_id: str | None = Form(None),
          auth: AuthContext = Depends(current_auth)):
    """Writes nothing."""
    content = file.file.read(READ_AT_MOST)
    listed, agreed = answer(lambda: runtime.student_list_queries.check(
        auth.account_id, iid, file.filename or '', content, cohort_id or None))
    return {'agreed': agreed, 'lines': [line(x) for x in listed.lines],
            'columns': [{'title': title, 'field': field} for title, field in listed.columns], 'unused': listed.unused}


@router.post('/institutions/{iid}/student-lists')
def enrol(iid: str, file: UploadFile = File(...), agreed: str = Form(...), cohort_id: str | None = Form(None),
          leave_out_wrong: bool = Form(False), auth: AuthContext = Depends(current_auth)):
    content = file.file.read(READ_AT_MOST)
    students = answer(lambda: runtime.student_list_commands.enrol(
        auth.account_id, iid, file.filename or '', content, cohort_id or None, agreed, leave_out_wrong))
    return {'enrolled': len(students), 'cohort_ids': sorted({s.cohort_id for s in students})}


@router.post('/institutions/{iid}/access-codes')
def slips(iid: str, req: CohortIn, auth: AuthContext = Depends(current_auth)):
    """The codes exist only in this document: a new one replaces them."""
    institution, issued = answer(lambda: runtime.student_access_commands.for_cohort(auth.account_id, iid, req.cohort_id))
    return Response(runtime.access_slips(institution, issued, datetime.now(UTC)), media_type='application/pdf',
                    headers=PRIVATE)


@router.post('/institutions/{iid}/students/{sid}/access-code')
def one(iid: str, sid: str, auth: AuthContext = Depends(current_auth)):
    _, issued = answer(lambda: runtime.student_access_commands.for_student(auth.account_id, iid, sid))
    return {'code': issued[0][1]}
