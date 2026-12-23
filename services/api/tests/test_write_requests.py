"""Every HTTP write is atomic, and idempotent when a key is sent."""
from __future__ import annotations

import os
import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import Column, MetaData, String, Table, create_engine, insert, select
from sqlalchemy.orm import sessionmaker

from app.shared.infrastructure.database import Base
from app.shared.infrastructure.idempotency import IdempotencyStore, RequestIdempotencyRow
from app.shared.infrastructure.unit_of_work import SessionProvider
from app.shared.infrastructure.write_requests import (
    SELF_MANAGED_PREFIXES,
    WriteRequestMiddleware,
    write_routes,
)

notes = Table("write_request_test_notes", MetaData(), Column("id", String(64), primary_key=True))


def _app(tmp_path):
    url = os.environ.get("PHASE21_POSTGRES_URL") or f"sqlite:///{tmp_path}/w.db"
    engine = create_engine(url)
    notes.drop(engine, checkfirst=True)
    notes.create(engine)
    Base.metadata.create_all(engine, tables=[RequestIdempotencyRow.__table__])
    sessions = SessionProvider(sessionmaker(engine))
    app = FastAPI()

    def write(note: str):
        with sessions() as s:
            s.execute(insert(notes).values(id=note))
            s.commit()

    @app.post("/notes/{note}")
    def create(note: str, fail: bool = False):
        write(note)
        if fail:
            raise HTTPException(422, "refused_after_writing")
        return {"note": note, "nonce": uuid.uuid4().hex}

    @app.post("/begin/{note}")
    def create_with_begin(note: str):
        with sessions.begin() as s:
            s.execute(insert(notes).values(id=note))
        raise HTTPException(409, "later_step_refused")

    router = APIRouter()

    @router.post("/{note}")
    def create_in_a_router(note: str):
        write(note)
        raise HTTPException(422, "refused_after_writing")

    app.include_router(router, prefix="/nested")
    app.add_middleware(WriteRequestMiddleware, sessions=sessions, store=IdempotencyStore(sessions),
                       identify=lambda header: header)

    def stored():
        with engine.connect() as c:
            return sorted(c.scalars(select(notes.c.id)))

    return TestClient(app), stored


def _headers(key):
    return {"Authorization": f"account-{uuid.uuid4().hex}" if key is None else "account-1",
            **({"Idempotency-Key": key} if key else {})}


def test_a_refused_request_leaves_nothing_behind(tmp_path):
    client, stored = _app(tmp_path)
    assert client.post("/notes/a?fail=true").status_code == 422
    assert client.post("/begin/b").status_code == 409
    assert client.post("/nested/c").status_code == 422
    assert stored() == []
    assert client.post("/notes/a").status_code == 200
    assert stored() == ["a"]


def test_the_same_key_runs_once_and_answers_the_same(tmp_path):
    client, stored = _app(tmp_path)
    headers = _headers(uuid.uuid4().hex)
    first = client.post("/notes/a", headers=headers)
    again = client.post("/notes/a", headers=headers)
    assert first.status_code == again.status_code == 200
    assert first.json() == again.json()
    assert again.headers["idempotent-replayed"] == "true"
    assert stored() == ["a"]
    other = client.post("/notes/b", headers=headers)
    assert other.status_code == 409
    assert stored() == ["a"]


def test_a_failed_attempt_can_be_retried_with_its_key(tmp_path):
    client, stored = _app(tmp_path)
    headers = _headers(uuid.uuid4().hex)
    assert client.post("/notes/a?fail=true", headers=headers).status_code == 422
    assert client.post("/notes/a?fail=true", headers=headers).status_code == 422
    assert stored() == []


def test_concurrent_duplicates_write_once(tmp_path):
    client, stored = _app(tmp_path)
    headers = _headers(uuid.uuid4().hex)
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda _: client.post("/notes/a", headers=headers), range(8)))
    codes = {r.status_code for r in answers}
    assert codes <= {200, 409, 500}
    assert 500 not in codes or not os.environ.get("PHASE21_POSTGRES_URL")
    assert stored() == ["a"]


def test_the_real_application_protects_its_writes():
    from app.main import app

    writes = {(method, path) for path, operations in app.openapi()["paths"].items()
              for method in (m.upper() for m in operations)
              if method in {"POST", "PUT", "PATCH", "DELETE"}}
    routes = write_routes(app)
    unprotected = [(method, path) for method, path in writes
                   if not any(method in methods and pattern.match(path.replace("{", "").replace("}", ""))
                              for methods, pattern, _ in routes)]
    assert not unprotected
    protected = [p for _, p in writes if not p.startswith(SELF_MANAGED_PREFIXES)]
    assert len(protected) > 250
