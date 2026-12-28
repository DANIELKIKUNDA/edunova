"""HTTP contract for new admissions screens: real auth and persisted data."""
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.runtime import runtime
from app.modules.campus.domain.model import CampusRole, UnitKind
from test_phase3_deep_phase4_admission_center import submitted
from test_university_lot2_security import member


def account():
    key = uuid4().hex
    client = TestClient(app, client=(f"lot2-{key}.example.test", 50000))
    response = client.post("/v1/identity/register", json={
        "display_name": "Utilisateur de recette", "email": f"{key}@example.test",
        "password": "Lot2-Fictitious!2027", "device_name": "Lot2 robot",
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_staff_screens_only_authorised_data_and_no_store():
    admin, institution, application, document = submitted(f"lot2-{uuid4().hex}")
    campaign = runtime.admissions_catalog_repo.campaign_any(application.campaign_id)
    program = runtime.campus_repo.unit(institution.id, campaign.program_unit_id)
    sibling = runtime.campus_commands.add_unit(admin, institution.id, kind=UnitKind.FACULTY,
                                               name="Autre", code="AUTRE")
    accounts = {role:account() for role in ("registrar", "faculty", "sibling", "student")}
    for role, data in accounts.items():
        runtime.campus_commands.invite_member(
            admin, institution.id, account_id=data["account_id"],
            role=CampusRole.ACADEMIC_ADMIN if role=="registrar" else
                 CampusRole.STUDENT if role=="student" else CampusRole.FACULTY_ADMIN,
            unit_id=sibling.id if role in ("sibling","student") else
                    program.parent_id if role=="faculty" else None)
        runtime.campus_commands.accept_invitation(data["account_id"],institution.id)
    client=TestClient(app)
    def call(role,method,path,expected=200,**kwargs):
        result=client.request(method,path,headers={"Authorization":"Bearer "+accounts[role]["access_token"]},**kwargs)
        assert result.status_code == expected, (role,method,path,result.status_code,result.text)
        assert result.headers.get("cache-control")=="no-store"
        return result
    catalog=f"/v1/admissions-catalog/institutions/{institution.id}/campaigns"
    center=f"/v1/admission-center/institutions/{institution.id}"
    students=f"/v1/student-records/institutions/{institution.id}/students"
    assert len(call("faculty","GET",catalog).json())==1
    assert call("sibling","GET",catalog).json()==[]
    call("student","GET",catalog,403)
    assert call("faculty","GET",catalog+"/"+campaign.id).json()["requirements"][0]["code"]=="DIPLOME"
    call("sibling","GET",catalog+"/"+campaign.id,403)
    assert call("faculty","GET",center+"/applications").json()[0]["application"]["id"]==application.id
    assert call("sibling","GET",center+"/applications").json()==[]
    call("student","GET",center+"/applications",403)
    review=call("faculty","POST",center+f"/applications/{application.id}/intake").json()
    call("sibling","GET",center+f"/reviews/{review['id']}",403)
    call("sibling","POST",center+f"/reviews/{review['id']}/complete",403,json={"expected_version":1})
    detail=call("faculty","GET",center+f"/reviews/{review['id']}").json()
    assert detail["documents"][0]["id"]==document.id and "storage_key" not in detail["documents"][0]
    bytes_response=call("faculty","GET",center+f"/reviews/{review['id']}/documents/{document.id}/content")
    assert bytes_response.content.startswith(b"%PDF-")
    call("sibling","GET",center+f"/reviews/{review['id']}/documents/{document.id}/content",403)
    call("student","GET",students,403)
    assert call("registrar","GET",students).json()==[]
