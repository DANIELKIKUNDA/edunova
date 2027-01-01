"""Run these races on isolated PostgreSQL; SQLite cannot certify row locks."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from app.runtime import runtime
from test_phase4_max_depth import complete_review
from test_candidate_applications_phase3 import consent

pytestmark=pytest.mark.skipif(runtime.engine.dialect.name!='postgresql',reason='requires PostgreSQL row-lock semantics')


def race(*actions):
    barrier=Barrier(len(actions))
    def attempt(fn):
        barrier.wait(timeout=10)
        try:return fn()
        except ValueError as exc:return str(exc)
    with ThreadPoolExecutor(max_workers=len(actions)) as pool:return list(pool.map(attempt,actions))


def test_admission_and_withdraw_serialize():
    owner,inst,application,review=complete_review('race-'+uuid4().hex)
    outcomes=race(
        lambda:runtime.admission_center_commands.decide(owner,inst.id,review.id,review.row_version,'admitted'),
        lambda:runtime.applications_commands.withdraw(application.account_id,application.id,application.row_version),
    )
    assert sum(isinstance(x,str) for x in outcomes)==1
    a=runtime.application_repo.get(application.id);r=runtime.admission_review_repo.get(review.id)
    assert not (a.state.value=='withdrawn' and r.state.value=='admitted')


def test_campaign_capacity_is_serialized_between_applicants():
    from sqlalchemy import update
    from app.modules.admissions_catalog.infrastructure.sqlalchemy_repo import AdmissionCampaignRow
    owner,inst,application,review=complete_review('race-cap-'+uuid4().hex)
    with runtime.sessions() as s:s.execute(update(AdmissionCampaignRow).where(AdmissionCampaignRow.id==application.campaign_id).values(capacity=1));s.commit()
    other=runtime.applications_commands.create('other-'+uuid4().hex,application.campaign_id,given_names='Autre',family_name='Fictif')
    doc=runtime.applications_commands.upload(other.account_id,other.id,'DIPLOME','autre.pdf','application/pdf',b'%PDF-1.4\nsecond')
    consent(other.account_id,other.id)
    other=runtime.applications_commands.submit(other.account_id,other.id,other.row_version)
    second=runtime.admission_center_commands.intake(owner,inst.id,other.id)
    runtime.admission_center_commands.review_document(owner,inst.id,second.id,doc.id,'accepted')
    second=runtime.admission_center_commands.mark_complete(owner,inst.id,second.id,second.row_version)
    outcomes=race(*[lambda r=r:runtime.admission_center_commands.decide(owner,inst.id,r.id,r.row_version,'admitted') for r in (review,second)])
    assert sum(isinstance(x,str) and 'capacity_reached' in x for x in outcomes)==1
    assert sum(runtime.admission_review_repo.get(r.id).state.value=='admitted' for r in (review,second))==1


def test_parallel_matriculation_returns_one_persistent_record():
    owner,inst,application,review=complete_review('race-matricule-'+uuid4().hex)
    review=runtime.admission_center_commands.decide(owner,inst.id,review.id,review.row_version,'admitted')
    campaign=runtime.admissions_catalog_repo.campaign_any(application.campaign_id)
    cohort=runtime.campus_commands.create_cohort(owner,inst.id,program_unit_id=campaign.program_unit_id,academic_period_id=campaign.academic_year_id,name='Promotion de recette',level='BAC1')
    runtime.academic_catalog_commands.bind_cohort(owner,inst.id,campaign.curriculum_id,cohort.id)
    outcomes=race(*[lambda:runtime.student_record_commands.matriculate(owner,inst.id,review.id,cohort.id)]*2)
    assert outcomes[0].id==outcomes[1].id
    assert outcomes[0].matricule==outcomes[1].matricule
    assert len(runtime.student_record_repo.registrations(outcomes[0].id))==1
