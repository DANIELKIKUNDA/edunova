"""Synthetic institute configuration through actual API, including access guards."""
from datetime import date
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext

@pytest.fixture
def institute():
    actor = f'pilot-owner-{uuid4().hex}'
    app.dependency_overrides[current_auth] = lambda: AuthContext(account_id=actor)
    try:
        with TestClient(app) as client:
            def as_actor(account):
                app.dependency_overrides[current_auth] = lambda: AuthContext(account_id=account)
            def post(path, data):
                response = client.post(path, json=data)
                assert response.status_code == 200, response.text
                return response.json()
            inst=post('/v1/campus/institutions',{'name':'Institut fictif','slug':f'pilot-{uuid4().hex}'})
            campus=f"/v1/campus/institutions/{inst['id']}"
            acad=f"/v1/academic/institutions/{inst['id']}"
            faculty=post(campus+'/units',{'kind':'faculty','name':'Sciences','code':'SCI'})
            program=post(campus+'/units',{'kind':'program','name':'Informatique','code':'INFO','parent_id':faculty['id']})
            year=post(campus+'/periods',{'kind':'academic_year','name':'2026-2027','starts_on':'2026-09-01','ends_on':'2027-07-31'})
            yield client,as_actor,post,actor,campus,acad,faculty,program,year
    finally:
        app.dependency_overrides.pop(current_auth,None)

def test_manual_course_creation_publication_and_tenant_guard(institute):
    client,as_actor,post,actor,campus,acad,faculty,program,year=institute
    draft=post(acad+'/curricula',{'program_unit_id':program['id'],'effective_academic_year_id':year['id'],'code':'INFO-BAC1','title':'Programme pilote'})
    path=acad+'/curricula/'+draft['id']
    course={'semester':1,'ue_code':'ue1','code':' algo101 ','title':'Algorithmique','credits':3,'total_hours':45}
    created=post(path+'/courses',course)
    assert created['code']=='ALGO101'
    assert client.post(path+'/courses',json=course).status_code==422
    for bad in ({'credits':-1},{'semester':0},{'title':'   '},{'total_hours':-1}):
        assert client.post(path+'/courses',json={**course,'code':'OTHER',**bad}).status_code==422
    detail=client.get(path).json()
    assert detail['courses'][0]['id']==created['id'] and detail['curriculum']['row_version']==2
    assert client.get(acad+'/curricula',params={'program_unit_id':program['id']}).json()[0]['id']==draft['id']
    assert client.post(path+'/publish',params={'expected_version':1}).status_code==422
    assert client.post(path+'/publish',params={'expected_version':2}).json()['state']=='published'
    assert client.post(path+'/courses',json={**course,'code':'OTHER'}).status_code==422
    year2=post(campus+'/periods',{'kind':'academic_year','name':'2027-2028','starts_on':'2027-09-01','ends_on':'2028-07-31'})
    co=post(campus+'/cohorts',{'program_unit_id':program['id'],'academic_period_id':year2['id'],'name':'BAC 1','level':'BAC1'})
    assert client.post(path+'/cohorts/'+co['id']).status_code==200
    earlier=post(campus+'/periods',{'kind':'academic_year','name':'2025-2026','starts_on':'2025-09-01','ends_on':'2026-07-31'})
    old_co=post(campus+'/cohorts',{'program_unit_id':program['id'],'academic_period_id':earlier['id'],'name':'BAC 1 ancien','level':'BAC1'})
    assert client.post(path+'/cohorts/'+old_co['id']).status_code==422
    semester=post(campus+'/periods',{'kind':'semester','name':'S1','starts_on':'2026-10-01','ends_on':'2027-02-01','parent_id':year['id']})
    own=post(campus+'/cohorts',{'program_unit_id':program['id'],'academic_period_id':semester['id'],'name':'BAC 1 S1','level':'BAC1'})
    assert client.post(path+'/cohorts/'+own['id']).status_code==200
    as_actor(f'outsider-{uuid4().hex}')
    assert client.get(acad+'/curricula').status_code==403
    assert client.post(path+'/courses',json=course).status_code==403

def test_faculty_admin_can_enroll_only_own_program(institute):
    client,as_actor,post,actor,campus,acad,faculty,program,year=institute
    other=post(campus+'/units',{'kind':'faculty','name':'Lettres','code':'LET'})
    other_program=post(campus+'/units',{'kind':'program','name':'Droit','code':'DRO','parent_id':other['id']})
    def cohort(p):
        return post(campus+'/cohorts',{'program_unit_id':p['id'],'academic_period_id':year['id'],'name':'BAC1','level':'BAC1'})
    own=cohort(program); outsider=cohort(other_program)
    faculty_admin=f'admin-{uuid4().hex}';student=f'student-{uuid4().hex}'
    for account,role,unit in [(faculty_admin,'faculty_admin',faculty['id']),(student,'student',program['id'])]:
        post(campus+'/members/invitations',{'account_id':account,'role':role,'unit_id':unit})
        as_actor(account);post(campus+'/members/accept',{});as_actor(actor)
    as_actor(faculty_admin)
    assert client.post(campus+'/cohorts/'+outsider['id']+'/enrollments',json={'student_account_id':student}).status_code==403
    path=campus+'/cohorts/'+own['id']+'/enrollments'
    first=post(path,{'student_account_id':student})
    assert post(path,{'student_account_id':student})['id']==first['id']

def test_suspended_institution_cannot_accept_invitation_or_mutate_curriculum(institute):
    client,as_actor,post,actor,campus,acad,faculty,program,year=institute
    account=f'pending-{uuid4().hex}'
    post(campus+'/members/invitations',{'account_id':account,'role':'student','unit_id':program['id']})
    draft=post(acad+'/curricula',{'program_unit_id':program['id'],'effective_academic_year_id':year['id'],'code':'INFO','title':'Pilote'})
    assert client.patch(campus,json={'state':'suspended','expected_version':1}).status_code==200
    assert client.post(acad+'/curricula/'+draft['id']+'/courses',json={'semester':1,'ue_code':'UE','code':'A','title':'A'}).status_code==403
    as_actor(account)
    assert client.post(campus+'/members/accept').status_code==403

def test_whitespace_only_structure_rejected(institute):
    client,as_actor,post,actor,campus,acad,faculty,program,year=institute
    assert client.post(campus+'/units',json={'kind':'faculty','name':'  ','code':'XX'}).status_code==422
    assert client.post(campus+'/periods',json={'kind':'academic_year','name':'  ','starts_on':'2028-09-01','ends_on':'2029-07-31'}).status_code==422
    assert client.post(campus+'/cohorts',json={'program_unit_id':program['id'],'academic_period_id':year['id'],'name':'   ','level':'BAC1'}).status_code==422

def test_membership_directory_is_private_and_calendar_is_institution_wide(institute):
    client,as_actor,post,actor,campus,acad,faculty,program,year=institute
    accounts={}
    for role in ('student','teacher','faculty_admin','auditor'):
        account=f'{role}-{uuid4().hex}';accounts[role]=account
        post(campus+'/members/invitations',{'account_id':account,'role':role,'unit_id':faculty['id']})
        as_actor(account);post(campus+'/members/accept',{});as_actor(actor)
    assert len(client.get(campus+'/members').json())==5
    for role in ('student','teacher'):
        as_actor(accounts[role])
        assert [m['account_id'] for m in client.get(campus+'/members').json()]==[accounts[role]]
    as_actor(accounts['faculty_admin'])
    assert client.post(campus+'/periods',json={'kind':'academic_year','name':'2028','starts_on':'2028-09-01','ends_on':'2029-07-31'}).status_code==403
    as_actor(accounts['auditor'])
    assert len(client.get(campus+'/members').json())==5

def test_lower_role_cannot_downgrade_suspend_or_reinvite_senior_member(institute):
    client,as_actor,post,actor,campus,acad,faculty,program,year=institute
    accounts={}
    for role in ('admin','rector','student'):
        account=f'{role}-{uuid4().hex}';accounts[role]=account
        post(campus+'/members/invitations',{'account_id':account,'role':role})
        as_actor(account);post(campus+'/members/accept',{});as_actor(actor)
    senior=campus+'/members/'+accounts['rector']
    student=campus+'/members/'+accounts['student']
    as_actor(accounts['admin'])
    assert client.patch(senior+'/role',json={'role':'student','expected_version':2}).status_code==403
    assert client.patch(senior+'/state',json={'state':'suspended','expected_version':2}).status_code==403
    assert client.patch(student+'/state',json={'state':'suspended','expected_version':2}).status_code==200
    as_actor(actor)
    assert client.patch(senior+'/state',json={'state':'suspended','expected_version':2}).status_code==200
    as_actor(accounts['admin'])
    assert client.post(campus+'/members/invitations',json={'account_id':accounts['rector'],'role':'student'}).status_code==403
    as_actor(actor)
    roster={m['account_id']:m for m in client.get(campus+'/members').json()}
    assert roster[accounts['rector']]['role']=='rector' and roster[accounts['rector']]['state']=='suspended'
