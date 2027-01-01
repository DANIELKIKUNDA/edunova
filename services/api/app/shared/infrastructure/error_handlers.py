"""Domain refusals that a route did not translate must not become 500."""
from __future__ import annotations

from sqlalchemy.exc import DataError, IntegrityError
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.shared.domain.errors import DomainError


def _answer(status: int):
    async def handle(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=status)
    return handle


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(PermissionError, _answer(403))
    app.add_exception_handler(ValueError, _answer(422))
    app.add_exception_handler(DomainError, _answer(422))

    @app.exception_handler(IntegrityError)
    async def conflict(_request, _error):
        # Typically the same record submitted twice; never leak SQL details.
        return JSONResponse(status_code=409, content={"detail": "data_conflict"})

    @app.exception_handler(DataError)
    async def invalid_data(_request, _error):
        # For example a value longer than its column (PostgreSQL only).
        return JSONResponse(status_code=422, content={"detail": "invalid_data"})
