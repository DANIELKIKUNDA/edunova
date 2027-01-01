"""Editorial commands are atomic, and the metrics route is closed to strangers."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.modules.editorial.application.commands import EditorialCommands
from app.modules.editorial.application.queries import EditorialQueries
from app.modules.editorial.domain.model import (
    ContentKind, EditorialMember, EditorialRole, RightsStatus, RiskLevel)
from app.modules.editorial.infrastructure.sqlalchemy_repo import SqlAlchemyEditorialRepository
from app.shared.infrastructure.database import Base
from app.shared.infrastructure.unit_of_work import SessionProvider


def test_a_command_that_fails_halfway_leaves_nothing_behind():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    sessions = SessionProvider(sessionmaker(engine, expire_on_commit=False))
    repo = SqlAlchemyEditorialRepository(sessions)
    repo.save_member(EditorialMember('owner', EditorialRole.OWNER, True))
    queries = EditorialQueries(repo)
    commands = EditorialCommands(queries, sessions, repo)
    item = commands.create_item(actor_id='owner', kind=next(iter(ContentKind)), title='Cours', faculty_domain='f',
                                program='p', level='l', semester=None, risk=RiskLevel.STANDARD,
                                rights_status=RightsStatus.AUTHORIZED)

    def broken(*args, **kwargs):
        raise RuntimeError('disk full')
    repo.save_item = broken  # the revision is written first, then the item fails
    with pytest.raises(RuntimeError):
        commands.add_revision(actor_id='owner', item_id=item.id, payload={'a': 1}, source_fingerprint='x')
    assert queries.item_revisions(item.id) == ()


def test_metrics_need_the_monitoring_token(monkeypatch):
    client = TestClient(app)
    monkeypatch.delenv('METRICS_TOKEN', raising=False)
    assert client.get('/v1/operations/metrics').status_code == 404
    monkeypatch.setenv('METRICS_TOKEN', 'monitoring-only')
    assert client.get('/v1/operations/metrics').status_code == 401
    assert client.get('/v1/operations/metrics', headers={'Authorization': 'Bearer guess'}).status_code == 401
    answer = client.get('/v1/operations/metrics', headers={'Authorization': 'Bearer monitoring-only'})
    assert answer.status_code == 200 and 'edunova_http' in answer.text
