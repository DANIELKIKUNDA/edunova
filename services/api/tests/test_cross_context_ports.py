"""One context reaching another through its published port, against real tables."""
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.modules.knowledge_graph.infrastructure.read_queries import SqlKnowledgeGraphReads
from app.modules.knowledge_graph.infrastructure.sqlalchemy_repo import NodeRow, RelationRow
import app.modules.official_documents.infrastructure.sqlalchemy_repo  # noqa: F401 (registers the tables)
from app.modules.official_documents.domain.model import (
    DocumentState, OfficialDocument, OfficialDocumentEvent)
from app.modules.service_desk.domain.model import RequestEvent, RequestKind, RequestState, ServiceRequest
from app.modules.service_desk.infrastructure.sqlalchemy_repo import (
    RequestEventRow, ServiceRequestRow, SqlServiceDeskRepository)
from app.shared.infrastructure.database import Base
from split_services import official_document_repo

NOW = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def sf():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    yield sessionmaker(engine, expire_on_commit=False)


def _request(kind, state, version):
    return ServiceRequest('r1', 'i1', 's1', 'a1', kind, 'subject', 'details', state, None, None, None, None,
                          version, NOW, NOW)


def _document(identifier, number):
    return OfficialDocument(identifier, 'i1', 's1', 'r1' if identifier == 'd1' else 'r2', number, 'certificate',
                            'title', 'a' * 64, b'pdf', identifier * 32, DocumentState.ISSUED, 'staff', NOW)


def _approve(sf, request_id='r1'):
    request = _request(next(iter(RequestKind)), RequestState.APPROVED, 3)
    request = ServiceRequest(**{**request.__dict__, 'id': request_id})
    SqlServiceDeskRepository(sf).create(request)
    return ServiceRequest(**{**request.__dict__, 'state': RequestState.FULFILLED, 'version': 4})


def _count(sf, row):
    with sf() as s:
        return len(s.scalars(select(row)).all())


def test_issuing_a_document_fulfils_the_request_in_the_same_commit(sf):
    fulfilled = _approve(sf)
    official_document_repo(sf).issue_with_fulfillment(
        _document('d1', 'n1'), fulfilled, 3, RequestEvent('e1', 'r1', 'staff', 'fulfilled', None, NOW),
        OfficialDocumentEvent('de1', 'i1', 'd1', 'staff', 'issued', None, NOW))
    stored = SqlServiceDeskRepository(sf).get('i1', 'r1')
    assert (stored.state, stored.output_document_ref, stored.version) == (RequestState.FULFILLED, 'd1', 4)
    assert _count(sf, RequestEventRow) == 1


def test_a_changed_request_blocks_the_document(sf):
    fulfilled = _approve(sf)
    repo = official_document_repo(sf)
    with pytest.raises(ValueError, match='official_document_request_concurrent_change'):
        repo.issue_with_fulfillment(_document('d1', 'n1'), fulfilled, 2,
                                    RequestEvent('e1', 'r1', 'staff', 'fulfilled', None, NOW))
    assert repo.get('i1', 'd1') is None and _count(sf, RequestEventRow) == 0


def test_replacing_a_document_supersedes_it_and_fulfils_the_new_request(sf):
    repo = official_document_repo(sf)
    repo.issue_with_fulfillment(_document('d1', 'n1'), _approve(sf), 3,
                                RequestEvent('e1', 'r1', 'staff', 'fulfilled', None, NOW))
    repo.replace_with_fulfillment(
        _document('d2', 'n2'), _approve(sf, 'r2'), 3, RequestEvent('e2', 'r2', 'staff', 'fulfilled', None, NOW),
        OfficialDocumentEvent('de2', 'i1', 'd2', 'staff', 'issued', None, NOW), 'd1', 'staff', 'correction', NOW)
    assert repo.get('i1', 'd1').state == DocumentState.REVOKED
    with sf() as s:
        assert s.get(ServiceRequestRow, 'r2').state == RequestState.FULFILLED.value


def test_only_the_published_graph_of_the_tenant_is_readable(sf):
    def node(identifier, tenant, state):
        return NodeRow(id=identifier, tenant_id=tenant, kind='concept', label=identifier, description='',
                       course_id='c1', state=state, origin='manual', version=1, created_at=NOW, updated_at=NOW)
    with sf() as s:
        s.add_all([node('n1', 'i1', 'published'), node('n2', 'i1', 'published'), node('n3', 'i1', 'draft'),
                   node('n4', 'i2', 'published')])
        s.add(RelationRow(id='l1', tenant_id='i1', source_id='n1', target_id='n2', kind='prerequisite',
                          rationale='', confidence=90, state='published', origin='manual', version=1,
                          created_by='staff', created_at=NOW, updated_at=NOW))
        s.commit()
    reads = SqlKnowledgeGraphReads(sf)
    concepts = reads.published_concepts('i1', ['c1'])
    assert {x.id for x in concepts} == {'n1', 'n2'}
    assert [x.id for x in reads.published_relations('i1', [x.id for x in concepts])] == ['l1']
