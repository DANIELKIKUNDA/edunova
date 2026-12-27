"""Pilot provider/cost controls; fake HTTP transport, no live provider/key."""
from __future__ import annotations

import io
import json
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from app.main import app
from app.runtime import runtime
from app.modules.assistant.infrastructure.budget import InMemoryDailyAiBudgetGate
from app.modules.assistant.infrastructure.provider_config import load_external_ai_providers
from app.modules.content_factory.application.authoring import WRITE_PROMPT
from app.modules.content_factory.domain.model import FactoryState

from test_fixes_D import account

client = TestClient(app)
QUOTE = "La fonction affine est une fonction dont la representation est une droite."


def processed_source(headers, *, risk='standard', rights='authorized', marker=None):
    b = io.BytesIO()
    pdf = canvas.Canvas(b)
    pdf.drawString(72, 760, QUOTE)
    if marker:
        pdf.drawString(72, 730, marker)
    pdf.showPage()
    pdf.save()
    batch = client.post('/v1/ingestion/batches', headers=headers,
        json={'name':'Cours pilote', 'defaults':{
            'content_kind':'course','faculty_domain':'Sciences','program':'Mathematiques',
            'level':'BAC1','semester':'S1','risk':risk,'rights_status':rights,'rights_note':'cours original autorise'}})
    assert batch.status_code == 200, batch.text
    bid = batch.json()['id']
    response = client.post(f'/v1/ingestion/batches/{bid}/files',
        headers={**headers,'Idempotency-Key':uuid4().hex},
        files={'file':('cours.pdf',b.getvalue(),'application/pdf')})
    assert response.status_code == 200, response.text
    doc = response.json()['id']
    client.post(f'/v1/ingestion/batches/{bid}/start',headers=headers,json={})
    while True:
        job = runtime.ingestion_commands.claim_job(worker_id='provider-pilot')
        assert job is not None
        if job.document_id == doc:
            runtime.ingestion_commands.process_job(worker_id='provider-pilot',job_id=job.id)
            return doc


def setup_writer(monkeypatch, *, limit=3, global_limit=3, provider='gemini', handler=None, allow_medical=False):
    from app.factory_provider_config import load_content_factory_writer
    seen=[]
    def fake(request):
        seen.append(request)
        data=json.loads(request.content)
        if handler is not None:
            return handler(request)
        assert data['messages'][0]['content'].startswith(WRITE_PROMPT)
        return httpx.Response(200,json={
            'choices':[{'message':{'content':json.dumps({'points':[{'text':'Une fonction affine se represente par une droite.', 'quote':QUOTE}]})}}],
            'usage':{'prompt_tokens':36,'completion_tokens':20}})
    original=httpx.Client
    monkeypatch.setattr(httpx,'Client',lambda **kw:original(transport=httpx.MockTransport(fake),**kw))
    writer=load_content_factory_writer({
        'CONTENT_FACTORY_AI_ENABLED':'true','CONTENT_FACTORY_AI_PRESET':provider,
        'CONTENT_FACTORY_AI_MODEL':'pilot-model','CONTENT_FACTORY_AI_API_KEY_ENV':'TEST_ONLY_KEY',
        'TEST_ONLY_KEY':'not-a-real-key','CONTENT_FACTORY_AI_DAILY_CALL_LIMIT':str(limit),
        'CONTENT_FACTORY_AI_ALLOW_ACADEMIC_MEDICINE':str(allow_medical).lower(),
    }, global_budget=InMemoryDailyAiBudgetGate(global_limit))
    monkeypatch.setattr(runtime.content_factory_commands,'writer',writer)
    return writer, seen


@pytest.mark.parametrize('provider,expected',[
    ('gemini','https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'),
    ('deepseek','https://api.deepseek.com/chat/completions'),
    ('openai','https://api.openai.com/v1/chat/completions'),
])
def test_factory_provider_presets_through_actual_http_api(monkeypatch,provider,expected):
    _,seen=setup_writer(monkeypatch,provider=provider)
    _,headers=account()
    did=processed_source(headers)
    body={'document_id':did,'requested_assets':['summary_express']}
    first=client.post('/v1/content-factory/runs',headers=headers,json=body)
    assert first.status_code==200,first.text
    rid=first.json()['id']
    again=client.post('/v1/content-factory/runs',headers=headers,json=body)
    assert again.json()['id']==rid
    completed=client.post(f'/v1/content-factory/runs/{rid}/process',headers=headers)
    assert completed.status_code==200,completed.text
    assert completed.json()['state']=='ready_for_review'
    assert len(seen)==1
    assert str(seen[0].url)==expected
    assert seen[0].headers['Authorization']=='Bearer not-a-real-key'
    assert json.loads(seen[0].content)['max_tokens']==2000
    assert 'not-a-real-key' not in completed.text
    data=client.get(f'/v1/content-factory/runs/{rid}/review-package',headers=headers).json()
    assert data['publication_allowed'] is False
    assert data['items'][0]['evidence']['quote']==QUOTE
    assert client.post(f'/v1/content-factory/runs/{rid}/process',headers=headers).status_code==200
    assert len(seen)==1


@pytest.mark.parametrize("local_limit,global_limit",[(0,3),(3,0)])
def test_zero_budget_fails_before_http_and_not_retried_by_worker(monkeypatch,local_limit,global_limit):
    _,seen=setup_writer(monkeypatch,limit=local_limit,global_limit=global_limit)
    _,headers=account()
    did=processed_source(headers)
    r=client.post('/v1/content-factory/runs',headers=headers,json={'document_id':did,'requested_assets':['summary_express']})
    rid=r.json()['id']
    reply=client.post(f'/v1/content-factory/runs/{rid}/process',headers=headers)
    assert reply.status_code==422
    assert not seen
    failed=runtime.content_factory_repository.get_run(rid)
    assert failed.state==FactoryState.FAILED
    assert not failed.awaits_processing


def test_failed_provider_response_spends_budget_and_is_sanitized(monkeypatch):
    _,seen=setup_writer(monkeypatch,limit=1,handler=lambda _:httpx.Response(502,text='server detail secret-material'))
    _,headers=account()
    did=processed_source(headers)
    r=client.post('/v1/content-factory/runs',headers=headers,json={'document_id':did,'requested_assets':['summary_express']})
    rid=r.json()['id']
    reply=client.post(f'/v1/content-factory/runs/{rid}/process',headers=headers)
    assert reply.status_code==422
    assert 'secret-material' not in reply.text
    assert runtime.content_factory_repository.get_run(rid).last_error=='factory_ai_provider_failed'
    assert not runtime.content_factory_repository.get_run(rid).awaits_processing
    assert client.post(f'/v1/content-factory/runs/{rid}/process',headers=headers).status_code==422
    assert len(seen)==1


def test_restricted_course_never_sent(monkeypatch):
    _,seen=setup_writer(monkeypatch)
    _,headers=account()
    did=processed_source(headers,rights='internal_only')
    reply=client.post('/v1/content-factory/runs',headers=headers,json={'document_id':did,'requested_assets':['summary_express']})
    assert reply.status_code==422
    assert not seen


def test_factory_baseline_run_does_not_switch_to_ai(monkeypatch):
    _,headers=account()
    did=processed_source(headers)
    r=client.post('/v1/content-factory/runs',headers=headers,json={'document_id':did,'requested_assets':['summary_express']})
    rid=r.json()['id']
    _,seen=setup_writer(monkeypatch)
    result=client.post(f'/v1/content-factory/runs/{rid}/process',headers=headers)
    assert result.status_code==200,result.text
    assert not seen


def test_provider_urls_do_not_accept_credentials_or_plaintext():
    from app.modules.assistant.infrastructure.provider_config import resolve_provider_base_url
    for unsafe in ('http://example.com/v1','https://user:secret@example.com/v1','https://example.com/v1?key=secret','https://example.com/#fragment'):
        with pytest.raises(RuntimeError,match='invalid_ai_provider_base_url'):
            resolve_provider_base_url(unsafe)
    with pytest.raises(RuntimeError,match='ai_provider_preset_endpoint_mismatch'):
        resolve_provider_base_url('https://example.com/v1',preset='gemini')
    providers,_=load_external_ai_providers({
        'AI_PROVIDERS_JSON':json.dumps([{'name':'google','preset':'gemini','api_key_env':'TEST_KEY',
            'models':[{'model':'test-model'}]}]),'TEST_KEY':'not-real'})
    assert providers[('google','test-model')].inner.base_url=='https://generativelanguage.googleapis.com/v1beta/openai'


def test_http_claim_visible_and_competing_worker_never_calls_provider(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    called=Event()
    finish=Event()
    def provider(_):
        # Separate independent DB access sees the committed claim while the
        # first API request is waiting on network transport.
        called.set()
        assert finish.wait(15)
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps({
            'points':[{'text':'Une fonction affine se represente par une droite.', 'quote':QUOTE}]})}}]})
    _,seen=setup_writer(monkeypatch,handler=provider)
    _,headers=account()
    did=processed_source(headers)
    rid=client.post('/v1/content-factory/runs',headers=headers,json={
        'document_id':did,'requested_assets':['summary_express']}).json()['id']
    path=f'/v1/content-factory/runs/{rid}/process'
    assert client.post(path).status_code==401
    assert not seen
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending=pool.submit(client.post,path,headers=headers)
        try:
            assert called.wait(10)
            run=runtime.content_factory_repository.get_run(rid)
            assert run.state==FactoryState.PROCESSING
            assert run.attempt==1
            refused=client.post(path,headers=headers)
            assert refused.status_code==422,refused.text
            assert len(seen)==1
        finally:
            finish.set()
        result=pending.result(timeout=15)
        assert result.status_code==200,result.text
        assert result.json()['state']=='ready_for_review'
    assert runtime.content_factory_repository.get_run(rid).attempt==1
    assert client.post(path,headers=headers).status_code==200
    assert len(seen)==1


def test_authored_expired_lease_not_auto_reclaimed_but_baseline_is():
    from datetime import UTC, datetime, timedelta
    from app.modules.content_factory.domain.model import FactoryRun
    from app.modules.content_factory.domain.ai_policy import REMOTE_AI_PIPELINE

    now=datetime.now(UTC)
    old=now-timedelta(seconds=60)
    remote=FactoryRun('r','d','c','a',FactoryState.QUEUED,REMOTE_AI_PIPELINE,'v','s','{}','[]',old,old).claimed('worker',old,30)
    assert not remote.awaits_reclaim(now)
    assert remote.claimed('human',now,30).attempt==2
    with pytest.raises(ValueError,match='factory_ai_lease_lost'):
        remote.ensure_current_claim(remote,now)
    baseline=FactoryRun('r','d','c','a',FactoryState.QUEUED,'local','v','s','{}','[]',old,old).claimed('worker',old,30)
    assert baseline.awaits_reclaim(now)


def test_long_plan_fails_before_first_provider_call():
    from app.modules.content_factory.application.authoring import AuthoredStudyMaterial
    from app.modules.content_factory.domain.authoring import SECTION_CHARS
    from app.modules.content_factory.application.ports import Written

    class Writer:
        max_calls=2
        calls=0
        def write(self, **_):
            self.calls+=1
            return Written('{}')
    writer=Writer()
    pages=[{'number':i,'text':'x'*SECTION_CHARS} for i in range(1,4)]
    with pytest.raises(ValueError,match='factory_ai_call_limit_exceeded'):
        list(AuthoredStudyMaterial(writer).assets(pages,{'summary_express'}))
    assert writer.calls==0


def test_same_prompt_in_one_attempt_reuses_result_only_locally():
    from app.modules.content_factory.application.authoring import AuthoredStudyMaterial
    from app.modules.content_factory.application.ports import Written

    class Writer:
        calls=0
        def write(self, **_):
            self.calls+=1
            return Written('{"points":[]}',5,10)
    writer=Writer()
    run=AuthoredStudyMaterial(writer)
    assert run._ask('s','u')==run._ask('s','u')
    assert run.calls==writer.calls==1 and run.cache_hits==1
    assert run.input_tokens==5 and run.output_tokens==10
    assert AuthoredStudyMaterial(writer)._ask('s','u')=={"points":[]}
    assert writer.calls==2


def test_authored_run_cannot_silently_become_baseline(monkeypatch):
    _,seen=setup_writer(monkeypatch)
    _,headers=account()
    did=processed_source(headers)
    rid=client.post('/v1/content-factory/runs',headers=headers,json={
        'document_id':did,'requested_assets':['summary_express']}).json()['id']
    monkeypatch.setattr(runtime.content_factory_commands,'writer',None)
    failure=client.post(f'/v1/content-factory/runs/{rid}/process',headers=headers)
    assert failure.status_code==422 and failure.json()['detail']=='factory_ai_unavailable'
    assert runtime.content_factory_repository.get_run(rid).state==FactoryState.FAILED
    assert not seen
    assert not runtime.content_factory_repository.assets(rid)


def test_factory_setup_disabled_by_default_and_shared_gate_required():
    from app.factory_provider_config import load_content_factory_writer
    gate=InMemoryDailyAiBudgetGate(3)
    assert load_content_factory_writer({},global_budget=gate) is None
    env={'CONTENT_FACTORY_AI_ENABLED':'true','CONTENT_FACTORY_AI_PRESET':'gemini',
         'CONTENT_FACTORY_AI_API_KEY_ENV':'FAKE_KEY','FAKE_KEY':'not-real',
         'CONTENT_FACTORY_AI_MODEL':'pilot'}
    with pytest.raises(RuntimeError,match='content_factory_ai_shared_budget_required'):
        load_content_factory_writer(env,global_budget=gate,production_like=True)
    with pytest.raises(RuntimeError,match='content_factory_ai_lease_too_short'):
        load_content_factory_writer({**env,'CONTENT_FACTORY_LEASE_SECONDS':'60'},global_budget=gate)
