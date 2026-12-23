"""SQLAlchemy unit of work.

Repositories keep calling `with self.sf() as s: ...; s.commit()`. Inside
`transaction()` they all receive the same session, where `commit` only flushes;
the real commit happens once, when the transaction ends.
"""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
from contextvars import ContextVar


class _State:
    def __init__(self, session):
        self.session = session
        self.failed = False


class _JoinedSession:
    """What a repository sees while a transaction is open."""

    def __init__(self, state):
        self._state = state

    def __getattr__(self, name):
        return getattr(self._state.session, name)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        if exc_type is None and not self._state.failed:
            # Later reads must come from the database, as with a fresh session.
            self._state.session.flush()
            self._state.session.expire_all()
        return False

    def begin(self):
        return nullcontext(self)  # already inside the outer transaction

    def commit(self):
        self._state.session.flush()

    def rollback(self):
        self._state.failed = True
        self._state.session.rollback()


class SessionProvider:
    """A session factory that can group several repositories in one transaction."""

    def __init__(self, session_factory):
        self._factory = session_factory
        self._current: ContextVar[_State | None] = ContextVar(f"unit_of_work_{id(self)}", default=None)

    def __call__(self):
        state = self._current.get()
        if state is None:
            return self._factory()
        if state.failed:
            raise RuntimeError("unit_of_work_already_failed")
        return _JoinedSession(state)

    def __getattr__(self, name):
        return getattr(self._factory, name)

    @contextmanager
    def transaction(self):
        if self._current.get() is not None:
            yield  # nested command: the outermost one commits
            return
        with self._factory() as session:
            state = _State(session)
            token = self._current.set(state)
            try:
                yield
                if state.failed:
                    raise RuntimeError("unit_of_work_already_failed")
                session.commit()
            except BaseException:
                session.rollback()
                raise
            finally:
                self._current.reset(token)
