"""Test helpers: one object over the command and query sides, for in-memory fakes."""
from contextlib import nullcontext

from app.modules.gradebook.application.commands import GradebookCommands
from app.modules.gradebook.application.queries import GradebookQueries
from app.modules.jury.application.commands import JuryCommands
from app.modules.jury.application.queries import JuryQueries


class NoTransaction:
    def transaction(self):
        return nullcontext()


class _Both:
    def __init__(self, commands, queries):
        object.__setattr__(self, "_commands", commands)
        object.__setattr__(self, "_queries", queries)

    def __setattr__(self, name, value):
        setattr(self._commands, name, value)

    def __getattr__(self, name):
        if hasattr(self._queries, name):
            return getattr(self._queries, name)
        return getattr(self._commands, name)


def gradebook_service(repo, campus, teaching, assignments, now, **kwargs):
    if not hasattr(repo, "lock_gradebook"):
        repo.lock_gradebook = lambda *args: None
    commands = GradebookCommands(repo, campus, teaching, assignments, NoTransaction(), now, **kwargs)
    return _Both(commands, GradebookQueries(repo, commands.access))


def jury_service(repo, campus, students, now, **kwargs):
    if not hasattr(repo, "lock_session"):
        repo.lock_session = lambda *args: None
    commands = JuryCommands(repo, campus, students, NoTransaction(), now, **kwargs)
    return _Both(commands, JuryQueries(repo, campus))
