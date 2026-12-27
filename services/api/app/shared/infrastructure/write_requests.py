"""Every write request is one transaction and can be made idempotent.

A response below 400 commits, anything else rolls back. With an
`Idempotency-Key` header, a repeated request gets the first answer again and
runs nothing.
"""
from __future__ import annotations

import hashlib
import inspect
import json

from fastapi.routing import iter_route_contexts
from sqlalchemy.exc import IntegrityError
from starlette.routing import compile_path

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
MAX_KEY = 128
# These must keep what they wrote even when they refuse (failed attempts,
# rejected provider events), or manage long-running job state themselves.
SELF_MANAGED_PREFIXES = ("/v1/identity", "/v1/ingestion", "/v1/payments")
# Only processing is self-managed; the factory commits its CAS claim before
# calling a remote provider, then records completion/failure independently.
SELF_MANAGED_PATHS = (compile_path("/v1/content-factory/runs/{run_id}/process")[0],)


class _Rollback(Exception):
    pass


class WriteRequestMiddleware:
    def __init__(self, app, *, sessions, store, identify):
        self.app = app
        self.sessions = sessions
        self.store = store
        self.identify = identify  # Authorization header -> account id or None
        self._routes = None

    async def __call__(self, scope, receive, send):
        endpoint = self._endpoint(scope) if scope["type"] == "http" else None
        # Async handlers run on the event loop: holding row locks across their
        # awaits could freeze the server, so uploads and webhooks stay outside.
        if endpoint is None or inspect.iscoroutinefunction(endpoint):
            return await self.app(scope, receive, send)

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        key = headers.get("idempotency-key", "").strip()
        if "idempotency_key" in inspect.signature(endpoint).parameters:
            key = ""  # the route already has its own rule for this header
        account = self.identify(headers.get("authorization")) if key else None
        if not account:
            key = ""
        if len(key) > MAX_KEY:
            return await _error(send, 422, "idempotency_key_too_long")

        body, more = b"", True
        while more:
            message = await receive()
            body += message.get("body", b"")
            more = message.get("more_body", False)
        delivered = False

        async def replay_body():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": body, "more_body": False}

        answer = []

        async def hold(message):
            answer.append(message)

        digest = hashlib.sha256(b"\0".join(
            (scope["method"].encode(), scope["path"].encode(), scope.get("query_string", b""), body))).hexdigest()
        try:
            with self.sessions.transaction():
                if key:
                    known = self.store.find(account, key)
                    if known:
                        return await _replay(send, known, digest)
                    self.store.claim(account, key, digest)
                await self.app(scope, replay_body, hold)
                status = answer[0]["status"]
                if status >= 400:
                    raise _Rollback()
                if key:
                    kind = dict(answer[0]["headers"]).get(b"content-type", b"").decode("latin-1")
                    self.store.complete(account, key, status, kind,
                                        b"".join(m.get("body", b"") for m in answer[1:]))
        except _Rollback:
            pass
        except IntegrityError:
            if not key:
                raise
            # The other request with this key has committed meanwhile.
            with self.sessions.transaction():
                known = self.store.find(account, key)
                if known:
                    return await _replay(send, known, digest)
            return await _error(send, 409, "idempotency_key_request_in_progress")
        # The client hears of success only after the commit.
        for message in answer:
            await send(message)

    def _endpoint(self, scope):
        """The handler of a write this middleware looks after, else None."""
        method, path = scope["method"], scope["path"]
        if (method not in WRITE_METHODS or path.startswith(SELF_MANAGED_PREFIXES)
                or any(pattern.match(path) for pattern in SELF_MANAGED_PATHS)):
            return None
        if self._routes is None:
            self._routes = write_routes(scope["app"])
        for methods, pattern, endpoint in self._routes:
            if method in methods and pattern.match(path):
                return endpoint
        return None


def write_routes(app):
    """(methods, path pattern, endpoint) in registration order, routers included."""
    found = []
    for route in iter_route_contexts(app.routes):
        methods = set(route.methods or ()) & WRITE_METHODS
        if methods:
            found.append((methods, compile_path(route.path)[0], route.endpoint))
    return found


async def _replay(send, known, digest):
    if known.request_hash != digest:
        return await _error(send, 409, "idempotency_key_reused_with_another_request")
    await _respond(send, known.status_code, known.content_type, known.response_body,
                   [(b"idempotent-replayed", b"true")])


async def _respond(send, status, content_type, body, extra=()):
    headers = [(b"content-type", content_type.encode("latin-1")),
               (b"content-length", str(len(body)).encode()), *extra]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


async def _error(send, status, code):
    await _respond(send, status, "application/json", json.dumps({"detail": code}).encode())
