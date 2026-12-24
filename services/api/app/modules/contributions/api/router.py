from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field

from app.modules.contributions.domain.model import MAX_PAPER_BYTES, PaperKind
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.runtime import runtime

router = APIRouter()


class ApproveBody(BaseModel):
    personal_data_removed: bool
    expected_version: int = Field(ge=1)
    note: str = ""


class RejectBody(BaseModel):
    note: str = Field(min_length=1, max_length=2000)
    expected_version: int = Field(ge=1)


def _wrap(fn):
    try:
        return fn()
    except PermissionError as e:
        raise HTTPException(403, str(e)) from e
    except ValueError as e:
        code = str(e)
        status = 404 if code == "paper_not_found" else 409 if "concurrent" in code or "already" in code else 422
        raise HTTPException(status, code) from e


def _paper(p):
    # The contributor is never named to other students.
    return {"id": p.id, "kind": p.kind.value, "title": p.title, "course_label": p.course_label,
            "program": p.program, "level": p.level, "academic_year": p.academic_year,
            "mime_type": p.file.mime_type, "size_bytes": p.file.size_bytes,
            "submitted_at": p.submitted_at.isoformat(), "state": p.state.value,
            "review_note": p.review_note, "row_version": p.row_version}


async def _read(upload: UploadFile) -> bytes:
    return await upload.read(MAX_PAPER_BYTES + 1)


@router.post("/papers", status_code=201)
async def share(kind: PaperKind = Form(...), title: str = Form(...), course_label: str = Form(...),
                program: str = Form(...), level: str = Form(...), academic_year: str = Form(""),
                file: UploadFile = File(...), auth: AuthContext = Depends(current_auth)):
    _wrap(lambda: runtime.rate_limiter.check(key=f"contributions:share:{auth.account_id}", limit=30, window_seconds=3600))
    payload = await _read(file)
    return _paper(_wrap(lambda: runtime.contribution_commands.share(
        auth.account_id, kind=kind, title=title, course_label=course_label, program=program, level=level,
        academic_year=academic_year, filename=file.filename or "epreuve", payload=payload, mime_type=file.content_type)))


@router.get("/papers")
def shared(program: str, level: str, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
           auth: AuthContext = Depends(current_auth)):
    return [_paper(x) for x in runtime.contribution_queries.shared(program=program, level=level, limit=limit, offset=offset)]


@router.get("/papers/mine")
def mine(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), auth: AuthContext = Depends(current_auth)):
    return [_paper(x) for x in runtime.contribution_queries.mine(auth.account_id, limit=limit, offset=offset)]


@router.get("/review")
def waiting(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), auth: AuthContext = Depends(current_auth)):
    return [_paper(x) for x in _wrap(lambda: runtime.contribution_queries.waiting(auth.account_id, limit=limit, offset=offset))]


@router.get("/papers/{paper_id}/file")
def download(paper_id: str, auth: AuthContext = Depends(current_auth)):
    paper, payload = _wrap(lambda: runtime.contribution_queries.download(auth.account_id, paper_id))
    return Response(payload, media_type=paper.file.mime_type,
                    headers={"Content-Disposition": "attachment", "X-Content-Type-Options": "nosniff"})


@router.put("/review/{paper_id}/file")
async def clean(paper_id: str, file: UploadFile = File(...), auth: AuthContext = Depends(current_auth)):
    payload = await _read(file)
    return _paper(_wrap(lambda: runtime.contribution_commands.clean(
        auth.account_id, paper_id, filename=file.filename or "epreuve", payload=payload, mime_type=file.content_type)))


@router.post("/review/{paper_id}/approve")
def approve(paper_id: str, body: ApproveBody, auth: AuthContext = Depends(current_auth)):
    return _paper(_wrap(lambda: runtime.contribution_commands.approve(auth.account_id, paper_id, **body.model_dump())))


@router.post("/review/{paper_id}/reject")
def reject(paper_id: str, body: RejectBody, auth: AuthContext = Depends(current_auth)):
    return _paper(_wrap(lambda: runtime.contribution_commands.reject(auth.account_id, paper_id, **body.model_dump())))
