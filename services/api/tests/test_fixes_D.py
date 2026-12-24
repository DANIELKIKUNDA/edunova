"""Proofs for the defects of block D: knowledge graph, factory, editorial, publication,
ingestion, sync and resumable uploads."""
from __future__ import annotations

import io
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from app.main import app
from app.runtime import runtime
from app.modules.content_factory.domain.model import FactoryRun, FactoryState
from app.modules.editorial.domain.model import (
    ContentKind, EditorialMember, EditorialRole, RightsStatus, RiskLevel)
from app.modules.identity.application.inputs import RegisterInput
from app.modules.ingestion.domain.model import (
    BatchDefaults, DocumentState, IngestionBatch, IngestionDocument, IngestionJob, JobState, PreflightStatus,
    BatchState)
from app.modules.publication.domain.model import release_preflight

client = TestClient(app)


def uid(prefix='x'):
    return f'{prefix}-{uuid.uuid4().hex[:12]}'


def pdf_bytes(text):
    b = io.BytesIO()
    c = canvas.Canvas(b)
    c.drawString(72, 760, text)
    c.drawString(72, 730, 'La membrane cellulaire controle les echanges et maintient homeostasie.')
    c.showPage()
    c.save()
    return b.getvalue()


def account():
    acc, tokens = runtime.identity_commands.register(RegisterInput(
        display_name='Block D', password='StrongPass!123', email=f'{uid("d")}@example.com',
        phone_number=None, device_name='studio'))
    runtime.editorial_repository.save_member(EditorialMember(acc.id, EditorialRole.OWNER, True))
    return acc.id, {'Authorization': f'Bearer {tokens.access_token}'}


# --- knowledge graph
kg = runtime.knowledge_graph_commands


def extraction(tenant, *candidates, submit=True):
    batch, items = kg.start_extraction(tenant, 'rev', 'a' * 64, None, 'author', list(candidates))
    if submit:
        kg.submit_extraction_review(tenant, batch.id, 'author')
    return batch, items


def node_candidate(label='Gradient'):
    return {'candidate_type': 'node', 'label': label, 'kind': 'concept', 'source_locator': 'p.1', 'confidence': 90}


def test_a_decided_candidate_cannot_be_decided_again():
    tenant = uid('t')
    a, b = kg.create_node(tenant, 'concept', 'A'), kg.create_node(tenant, 'concept', 'B')
    _, items = extraction(tenant, {'candidate_type': 'relation', 'source_label': 'A', 'target_label': 'B',
                                   'kind': 'prerequisite_of', 'source_locator': 'p.2', 'confidence': 90})
    kg.accept_candidate(tenant, items[0].id, 'reviewer')
    with pytest.raises(ValueError, match='candidate_already_decided'):
        kg.accept_candidate(tenant, items[0].id, 'reviewer')
    with pytest.raises(ValueError, match='candidate_already_decided'):
        kg.reject_candidate(tenant, items[0].id, 'reviewer')
    assert len(runtime.knowledge_graph_repository.relations(tenant)) == 1


def test_a_decision_taken_meanwhile_is_not_overwritten():
    tenant = uid('t')
    _, items = extraction(tenant, node_candidate())
    repo = runtime.knowledge_graph_repository
    stale = repo.candidate(tenant, items[0].id)
    kg.reject_candidate(tenant, items[0].id, 'reviewer')
    with pytest.raises(ValueError, match='candidate_concurrent_modification'):
        repo.decide_candidate(replace(stale, state=stale.state.ACCEPTED), expected_state=stale.state)


def test_rejection_needs_a_batch_in_review():
    tenant = uid('t')
    batch, items = extraction(tenant, node_candidate(), submit=False)
    with pytest.raises(ValueError, match='batch_review_required'):
        kg.reject_candidate(tenant, items[0].id, 'reviewer')
    kg.submit_extraction_review(tenant, batch.id, 'author')
    kg.reject_candidate(tenant, items[0].id, 'author')


def test_only_a_draft_batch_is_submitted():
    tenant = uid('t')
    batch, _ = extraction(tenant, node_candidate())
    with pytest.raises(ValueError, match='batch_draft_required'):
        kg.submit_extraction_review(tenant, batch.id, 'author')


def test_opposite_dependencies_cannot_both_be_published():
    tenant = uid('t')
    a, b = kg.create_node(tenant, 'concept', 'A'), kg.create_node(tenant, 'concept', 'B')
    one = kg.propose_relation(tenant, a.id, b.id, 'prerequisite_of', 'x', 90, 'u')
    two = kg.propose_relation(tenant, b.id, a.id, 'prerequisite_of', 'y', 90, 'u')
    kg.validate_relation(tenant, one.id, 'r')
    kg.validate_relation(tenant, two.id, 'r')
    kg.publish_relation(tenant, one.id, 'p')
    with pytest.raises(ValueError, match='dependency_cycle'):
        kg.publish_relation(tenant, two.id, 'p')


# --- content factory
def stored_run(state, *, attempt, lease=None, document_id=None):
    now = datetime.now(UTC)
    run = FactoryRun(str(uuid.uuid4()), document_id or uid('doc'), None, 'a', state, 'p', 'v', 's' * 64, '{}',
                     '["rag_chunk"]', now, now, attempt=attempt, max_attempts=3, lease_owner='dead' if lease else None,
                     lease_expires_at=now + lease if lease else None)
    runtime.content_factory_repository.save_run(run)
    return run


def processed_document(headers):
    batch = client.post('/v1/ingestion/batches', headers=headers, json={'name': 'Factory source', 'defaults': {
        'content_kind': 'course', 'faculty_domain': 'Medecine', 'program': uid('prog'), 'level': 'BAC1',
        'semester': 'S1', 'risk': 'medical', 'rights_status': 'authorized', 'rights_note': 'test'}}).json()
    doc = client.post(f"/v1/ingestion/batches/{batch['id']}/files", headers={**headers, 'Idempotency-Key': uid()},
                      files={'file': ('c.pdf', pdf_bytes(f'Introduction a la cellule {uid()}'),
                                      'application/pdf')}).json()
    client.post(f"/v1/ingestion/batches/{batch['id']}/start", headers=headers, json={})
    while True:
        job = runtime.ingestion_commands.claim_job(worker_id='d-worker')
        if job.document_id == doc['id']:
            runtime.ingestion_commands.process_job(worker_id='d-worker', job_id=job.id)
            return doc['id']
        # Jobs left queued by other test files stay leased, out of the way.


def test_abandoned_run_is_reclaimed():
    actor, headers = account()
    document = processed_document(headers)
    run = stored_run(FactoryState.PROCESSING, attempt=1, lease=-timedelta(seconds=1), document_id=document)
    assert run.id in {r.id for r in runtime.content_factory_queries.runs_to_process(limit=10000)}
    out = runtime.content_factory_commands.process(actor, run.id)
    assert out.attempt == 2 and out.state == FactoryState.READY_FOR_REVIEW


def test_live_lease_is_respected_and_abandoned_run_can_be_cancelled():
    actor, _ = account()
    live = stored_run(FactoryState.PROCESSING, attempt=1, lease=timedelta(minutes=5))
    with pytest.raises(ValueError, match='factory_run_not_processable'):
        runtime.content_factory_commands.process(actor, live.id)
    with pytest.raises(ValueError, match='without_worker_ack'):
        runtime.content_factory_commands.cancel(actor, live.id)
    dead = stored_run(FactoryState.PROCESSING, attempt=3, lease=-timedelta(seconds=1))
    assert runtime.content_factory_commands.cancel(actor, dead.id).state == FactoryState.CANCELLED


def test_direct_processing_respects_max_attempts():
    actor, _ = account()
    for run in (stored_run(FactoryState.FAILED, attempt=3),
                stored_run(FactoryState.PROCESSING, attempt=3, lease=-timedelta(seconds=1))):
        with pytest.raises(ValueError, match='factory_run_attempts_exhausted'):
            runtime.content_factory_commands.process(actor, run.id)


def test_a_run_taken_meanwhile_is_not_overwritten():
    run = stored_run(FactoryState.QUEUED, attempt=0)
    repo = runtime.content_factory_repository
    claimed = run.claimed('w1', datetime.now(UTC), 60)
    repo.replace_run(claimed, expected=run)
    with pytest.raises(ValueError, match='factory_run_concurrent_modification'):
        repo.replace_run(run.claimed('w2', datetime.now(UTC), 60), expected=run)


# --- editorial and publication
def test_archived_item_is_not_archived_again():
    actor, _ = account()
    cmd = runtime.editorial_commands
    item = cmd.create_item(actor_id=actor, kind=ContentKind.SUMMARY, title='T', faculty_domain='f', program='p',
                           level='l', semester=None, risk=RiskLevel.STANDARD, rights_status=RightsStatus.AUTHORIZED)
    cmd.archive(actor_id=actor, item_id=item.id)
    with pytest.raises(ValueError, match='archived_item_is_immutable'):
        cmd.archive(actor_id=actor, item_id=item.id)


def test_preflight_refuses_internal_only_rights():
    item = SimpleNamespace(state='published', published_revision_id='r', rights_status=RightsStatus.INTERNAL_ONLY,
                           faculty_domain='f', program='p', level='l')
    report = release_preflight(item, SimpleNamespace(item_id='i'), 'i', 'r')
    assert not report['passed']
    assert [c['code'] for c in report['checks'] if not c['passed']] == ['rights_clear']


# --- ingestion
class DownScanner:
    def scan(self, payload, *, filename):
        raise RuntimeError('malware_scanner_unavailable')


def test_scanner_outage_does_not_reject_the_document(monkeypatch):
    _, headers = account()
    batch = client.post('/v1/ingestion/batches', headers=headers, json={'name': 'Outage', 'defaults': {
        'content_kind': 'course', 'faculty_domain': 'f', 'program': uid('prog'), 'level': 'l', 'semester': 'S1',
        'risk': 'standard', 'rights_status': 'authorized', 'rights_note': ''}}).json()
    send = lambda: client.post(f"/v1/ingestion/batches/{batch['id']}/files",
                               headers={**headers, 'Idempotency-Key': 'outage'},
                               files={'file': ('c.pdf', pdf_bytes(batch['id']), 'application/pdf')})
    monkeypatch.setattr(runtime.ingestion_commands, 'scanner', DownScanner())
    down = send()
    assert down.status_code == 503 and down.json()['detail'] == 'malware_scanner_unavailable'
    assert runtime.ingestion_repository.list_documents(batch['id']) == ()
    monkeypatch.undo()
    assert send().json()['state'] == 'accepted'


def leased_job(batch_id, now):
    did, jid = uid('doc'), uid('job')
    repo = runtime.ingestion_repository
    repo.save_document(IngestionDocument(did, batch_id, uid(), 'x.pdf', 'application/pdf', 'application/pdf', 10,
                                         uuid.uuid4().hex * 2, 'x', 1, None, None, DocumentState.PROCESSING,
                                         PreflightStatus.PASSED, None, None, now, now))
    job = IngestionJob(jid, batch_id, did, JobState.LEASED, 50, 1, 3, now, 'dead', now - timedelta(seconds=1),
                       now, now, None, None, now, now)
    repo.save_job(job)
    _leased.append(job.id)
    return job


_leased: list[str] = []


@pytest.fixture(autouse=True)
def _leave_no_job_behind():
    """Other test files claim whatever is queued in the shared database."""
    yield
    repo = runtime.ingestion_repository
    while _leased:
        job = repo.get_job(_leased.pop())
        repo.save_job(replace(job, state=JobState.CANCELLED, lease_owner=None, lease_expires_at=None))


def test_recovery_reaches_batches_beyond_the_first_page(monkeypatch):
    now = datetime.now(UTC)
    old = now - timedelta(days=3650)
    bid = uid('batch')
    defaults = BatchDefaults('course', 'f', 'p', 'l', 'S1', 'standard', 'authorized', '')
    runtime.ingestion_repository.save_batch(IngestionBatch(bid, 'Old', 'system', BatchState.RUNNING, defaults, 2,
                                                           'a' * 64, old, old))
    job = leased_job(bid, now)
    # The batch is older than every batch a single page would return.
    monkeypatch.setattr(runtime.ingestion_repository, 'list_batches', lambda **_: ())
    assert runtime.ingestion_commands.recover_expired_leases_internal() >= 1
    assert runtime.ingestion_repository.get_document(job.document_id).state == DocumentState.QUEUED


def test_recovery_does_not_undo_a_job_that_finished_meanwhile(monkeypatch):
    now = datetime.now(UTC)
    job = leased_job(uid('batch'), now)
    repo = runtime.ingestion_repository
    original = IngestionJob.lease_expired

    def finish_first(self, at):
        if self.id == job.id:
            repo.save_job(replace(job, state=JobState.SUCCEEDED, lease_owner=None, lease_expires_at=None))
        return original(self, at)

    monkeypatch.setattr(IngestionJob, 'lease_expired', finish_first)
    repo.recover_expired_leases(now=now)
    assert repo.get_job(job.id).state == JobState.SUCCEEDED


# --- sync
def test_replay_of_a_rejected_mutation_stays_rejected():
    _, headers = account()
    device = uid('dev')
    r = client.post('/v1/sync/devices', headers=headers,
                    json={'device_id': device, 'name': 'd', 'platform': 'web', 'app_version': '1'})
    assert r.status_code < 300, r.text
    body = {'device_id': device, 'mutations': [{
        'mutation_id': uid('mut'), 'entity_type': 'quiz_attempt', 'entity_id': 'a1', 'operation': 'delete',
        'payload': {}, 'base_version': None, 'client_modified_at': datetime.now(UTC).isoformat()}]}
    first = client.post('/v1/sync/push', headers=headers, json=body).json()['outcomes'][0]
    replay = client.post('/v1/sync/push', headers=headers, json=body).json()['outcomes'][0]
    assert first['disposition'] == 'rejected'
    assert replay['disposition'] == 'rejected'
    assert replay['reason'] == 'append_only_entity_cannot_delete'


# --- resumable upload
def test_conflicting_chunk_does_not_replace_the_stored_one():
    from test_candidate_applications_phase3 import setup_open
    _, _, campaign = setup_open()
    who = uid('cand')
    cmd = runtime.applications_commands
    x = cmd.create(who, campaign.id, given_names='A', family_name='B')
    payload = b'%PDF-1.7\nfirst'
    up = cmd.begin_upload(who, x.id, 'DIPLOME', 'x.pdf', 'application/pdf', len(payload), 1)
    cmd.upload_chunk(who, x.id, up.id, 0, payload)
    with pytest.raises(ValueError, match='application_upload_chunk_conflict'):
        cmd.upload_chunk(who, x.id, up.id, 0, b'%PDF-1.7\nother')
    assert runtime.ingestion_storage.read(f'application-chunks/{up.id}/0000') == payload
    cmd.upload_chunk(who, x.id, up.id, 0, payload)  # an identical replay stays accepted
