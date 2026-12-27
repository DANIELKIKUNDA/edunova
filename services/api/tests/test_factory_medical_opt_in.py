"""Medical policy using a neutral synthetic academic text, never patient data."""
from __future__ import annotations

import json
import httpx
import pytest
from app.runtime import runtime
from app.modules.content_factory.domain.model import FactoryState
from app.modules.editorial.domain.model import HIGH_RISK_CHECKS
from test_factory_provider_pilot import account, client, processed_source, setup_writer

CONSENT = {
    'academic_only':True, 'no_patient_or_personal_data':True,
    'no_individual_clinical_advice':True, 'rights_and_transfer_authorized':True,
    'qualified_review_confirmed':True,
}


def request(did, consent=None):
    return {'document_id':did,'requested_assets':['summary_express'],
            **({'remote_medical_consent':consent} if consent is not None else {})}


def approved_source(headers, did):
    eid=runtime.ingestion_repository.get_result_for_document(did).editorial_item_id
    reviewer_id,reviewer_headers=account()
    appointed=client.put('/v1/editorial/members',headers=headers,json={
        'account_id':reviewer_id,'role':'reviewer','active':True})
    assert appointed.status_code==200,appointed.text
    submitted=client.post(f'/v1/editorial/items/{eid}/submit-review',headers=headers,json={})
    assert submitted.status_code==200,submitted.text
    reviewed=client.post(f'/v1/editorial/items/{eid}/review',headers=reviewer_headers,json={
        'approve':True,'checklist':dict.fromkeys(HIGH_RISK_CHECKS,True)})
    assert reviewed.status_code==200,reviewed.text
    return eid,reviewer_id


def test_medical_off_even_with_full_consent(monkeypatch):
    _,seen=setup_writer(monkeypatch)
    _,headers=account()
    did=processed_source(headers,risk='medical')
    approved_source(headers,did)
    r=client.post('/v1/content-factory/runs',headers=headers,json=request(did,CONSENT))
    assert r.status_code==422 and r.json()['detail']=='factory_ai_medical_opt_in_required'
    assert not seen


def test_medical_opt_in_still_requires_consent_and_review(monkeypatch):
    _,seen=setup_writer(monkeypatch,allow_medical=True)
    _,headers=account()
    did=processed_source(headers,risk='medical')
    assert client.post('/v1/content-factory/runs',headers=headers,json=request(did)).json()['detail']=='factory_ai_medical_consent_required'
    denied=client.post('/v1/content-factory/runs',headers=headers,json=request(did,CONSENT))
    assert denied.status_code==422 and denied.json()['detail']=='factory_ai_medical_source_review_required'
    approved_source(headers,did)
    incomplete=client.post('/v1/content-factory/runs',headers=headers,json=request(did,{**CONSENT,'no_patient_or_personal_data':False}))
    assert incomplete.status_code==422
    forged=client.post('/v1/content-factory/runs',headers=headers,json=request(did,{**CONSENT,'no_patient_or_personal_data':'true'}))
    assert forged.status_code==422
    assert not seen


def test_medical_explicit_consent_is_bound_to_review_and_generated_draft_only(monkeypatch):
    _,seen=setup_writer(monkeypatch,allow_medical=True)
    _,headers=account()
    did=processed_source(headers,risk='medical')
    eid,reviewer_id=approved_source(headers,did)
    r=client.post('/v1/content-factory/runs',headers=headers,json=request(did,CONSENT))
    assert r.status_code==200,r.text
    rid=r.json()['id']
    stored=json.loads(r.json()['academic_context_json'])['remote_medical_consent']
    assert stored['declarations']==CONSENT
    assert stored['review']['reviewer_id']==reviewer_id
    assert stored['source_sha256']==r.json()['source_sha256']
    assert stored['review']['revision_id']==runtime.editorial_repository.get_item(eid).current_revision_id
    assert 'not-a-real-key' not in r.text
    repeat=client.post('/v1/content-factory/runs',headers=headers,json=request(did,CONSENT))
    assert repeat.status_code==200 and repeat.json()['id']==rid
    out=client.post(f'/v1/content-factory/runs/{rid}/process',headers=headers)
    assert out.status_code==200,out.text
    assert out.json()['state']=='ready_for_review'
    assert len(seen)==1
    assert 'académique' in json.loads(seen[0].content)['messages'][0]['content'].lower()
    review=client.get(f'/v1/content-factory/runs/{rid}/review-package',headers=headers)
    assert review.status_code==200 and review.json()['publication_allowed'] is False
    release=client.post(f'/v1/content-factory/runs/{rid}/release',headers=headers)
    assert release.status_code==422 and release.json()['detail']=='factory_ai_medical_draft_only'
    assert client.post(f'/v1/content-factory/runs/{rid}/process',headers=headers).status_code==200
    assert len(seen)==1


@pytest.mark.parametrize('change',['reviewer_inactive','different_provider','operator_off','new_revision'])
def test_medical_authorization_rechecked_before_network(monkeypatch,change):
    _,seen=setup_writer(monkeypatch,allow_medical=True)
    _,headers=account()
    did=processed_source(headers,risk='medical')
    eid,reviewer=approved_source(headers,did)
    result=client.post('/v1/content-factory/runs',headers=headers,json=request(did,CONSENT))
    assert result.status_code==200,result.text
    rid=result.json()['id']
    seen2=[]
    if change=='reviewer_inactive':
        assert client.put('/v1/editorial/members',headers=headers,json={
            'account_id':reviewer,'role':'reviewer','active':False}).status_code==200
    elif change=='different_provider':
        _,seen2=setup_writer(monkeypatch,allow_medical=True,provider='deepseek')
    elif change=='operator_off':
        _,seen2=setup_writer(monkeypatch,allow_medical=False)
    else:
        item=runtime.editorial_repository.get_item(eid)
        changed=client.post(f'/v1/editorial/items/{eid}/revisions',headers=headers,
            json={'payload':{},'source_fingerprint':item.source_fingerprint})
        assert changed.status_code==200,changed.text
    blocked=client.post(f'/v1/content-factory/runs/{rid}/process',headers=headers)
    assert blocked.status_code==422,blocked.text
    run=runtime.content_factory_repository.get_run(rid)
    assert run.state==FactoryState.FAILED and not run.awaits_processing
    assert not seen and not seen2


def test_medical_failed_attempt_is_not_automatically_retried_or_refunded(monkeypatch):
    _,seen=setup_writer(monkeypatch,allow_medical=True,limit=1,
        handler=lambda _:httpx.Response(502,text='private-provider-error'))
    _,headers=account()
    did=processed_source(headers,risk='medical')
    approved_source(headers,did)
    created=client.post('/v1/content-factory/runs',headers=headers,json=request(did,CONSENT))
    assert created.status_code==200,created.text
    rid=created.json()['id']
    path=f'/v1/content-factory/runs/{rid}/process'
    result=client.post(path,headers=headers)
    assert result.status_code==422 and 'private-provider-error' not in result.text
    run=runtime.content_factory_repository.get_run(rid)
    assert not run.awaits_processing
    assert client.post(path,headers=headers).status_code==422
    assert len(seen)==1


def test_high_stakes_and_patient_marker_never_allowed(monkeypatch):
    from app.modules.content_factory.domain.ai_policy import ensure_academic_medical_text_screened
    _,seen=setup_writer(monkeypatch,allow_medical=True)
    _,headers=account()
    did=processed_source(headers,risk='high_stakes')
    r=client.post('/v1/content-factory/runs',headers=headers,json=request(did,CONSENT))
    assert r.status_code==422 and r.json()['detail']=='factory_ai_source_not_authorized'
    # A generic marker, no real or fictitious identifiable value.
    with pytest.raises(ValueError,match='factory_ai_medical_personal_data_suspected'):
        ensure_academic_medical_text_screened([{'number':1,'text':'Patient ID : [masqué]'}])
    assert not seen


def test_patient_record_header_is_rejected_at_http_entrypoint_even_if_reviewed(monkeypatch):
    _,seen=setup_writer(monkeypatch,allow_medical=True)
    _,headers=account()
    # Marker only, deliberately no actual or fictitious patient identity.
    did=processed_source(headers,risk='medical',marker='Patient ID : [masque]')
    approved_source(headers,did)
    r=client.post('/v1/content-factory/runs',headers=headers,json=request(did,CONSENT))
    assert r.status_code==422 and r.json()['detail']=='factory_ai_medical_personal_data_suspected'
    assert not seen


def test_remote_medical_draft_cannot_be_released_by_owner_even_if_ready():
    from datetime import UTC,datetime
    from app.modules.content_factory.domain.model import FactoryRun
    from app.modules.content_factory.domain.ai_policy import REMOTE_AI_PIPELINE

    now=datetime.now(UTC)
    historical=FactoryRun('r','d','c','a',FactoryState.READY_FOR_REVIEW,REMOTE_AI_PIPELINE,'v','s',
                          '{"risk":"medical"}','[]',now,now)
    with pytest.raises(ValueError,match='factory_ai_medical_draft_only'):
        historical.ensure_releasable()
