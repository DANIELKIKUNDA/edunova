"""All the writes of one command succeed together, or none does."""
from __future__ import annotations

from functools import wraps
from typing import ContextManager, Protocol


class UnitOfWork(Protocol):
    def transaction(self) -> ContextManager[None]: ...


def transactional(method):
    """Runs a command method inside its object's unit of work (`self.unit_of_work`)."""
    @wraps(method)
    def run(self, *args, **kwargs):
        with self.unit_of_work.transaction():
            return method(self, *args, **kwargs)
    return run
