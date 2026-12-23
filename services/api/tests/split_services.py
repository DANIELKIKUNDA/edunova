"""Test helpers: one object over the command and query sides, for in-memory fakes."""
from contextlib import nullcontext

from app.modules.gradebook.application.commands import GradebookCommands
from app.modules.gradebook.application.queries import GradebookQueries
from app.modules.jury.application.commands import JuryCommands
from app.modules.jury.application.queries import JuryQueries
from app.modules.service_desk.application.commands import ServiceDeskCommands
from app.modules.service_desk.application.queries import ServiceDeskQueries
from app.modules.placements.application.commands import PlacementCommands
from app.modules.placements.application.queries import PlacementQueries
from app.modules.research.application.commands import ResearchCommands
from app.modules.research.application.queries import ResearchQueries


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


def service_desk_service(repo, campus, students, now, **kwargs):
    queries = ServiceDeskQueries(repo, campus, students)
    commands = ServiceDeskCommands(repo, queries, campus, students, NoTransaction(), now, **kwargs)
    return _Both(commands, queries)


def placements_service(repo, campus, students, now, **kwargs):
    queries = PlacementQueries(repo, campus, students)
    commands = PlacementCommands(repo, queries, campus, students, NoTransaction(), now, **kwargs)
    return _Both(commands, queries)


def research_service(repo, campus, students, now, **kwargs):
    queries = ResearchQueries(repo, campus, students)
    commands = ResearchCommands(repo, queries, campus, students, NoTransaction(), now, **kwargs)
    return _Both(commands, queries)
