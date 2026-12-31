"""Real API + storage acceptance for institution administration.

Stable identifiers/hierarchy/dates are never rewritten by name correction.
"""
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_organization_edits_and_membership_scope():
    suffix = uuid4().hex
    client = TestClient(app, client=(f"organization-{suffix}.example.test", 50000))

    def call(method, path, auth=None, status=200, **kwargs):
        response = client.request(method, "/v1" + path, headers=auth, **kwargs)
        assert response.status_code == status, (method, path, response.status_code, response.text)
        return response.json()

    def account(role):
        result = call("POST", "/identity/register", status=201, json={
            "display_name": f"Organisation {role}",
            "email": f"organization-{role}-{suffix}@example.test",
            "password": "Robot-Test-Password!2027", "device_name": "organisation",
        })
        return result["account_id"], {"Authorization": "Bearer " + result["access_token"]}

    _, owner = account("owner")
    faculty_id, faculty_admin = account("faculty-admin")
    student_id, student = account("student")
    _, outsider = account("outsider")
    inst = call("POST", "/campus/institutions", owner, json={
        "name": "Université fictive", "slug": f"organization-{suffix}", "country_code": "CD",
    })
    path = f"/campus/institutions/{inst['id']}"
    foreign = call("POST", "/campus/institutions", outsider, json={
        "name": "Université étrangère", "slug": f"organization-foreign-{suffix}",
    })
    foreign_path = f"/campus/institutions/{foreign['id']}"

    def unit(kind, name, code, parent=None, base=path, auth=owner):
        return call("POST", base + "/units", auth, json={
            "kind": kind, "name": name, "code": code, "parent_id": parent,
        })

    main = unit("campus", "Site principal", "MAIN")
    own = unit("faculty", "Sciences", "SCI", main["id"])
    other = unit("faculty", "Droit", "DRT", main["id"])
    dep = unit("department", "Mathématiques", "MAT", own["id"])
    prog = unit("program", "Informatique", "INF", dep["id"])
    other_prog = unit("program", "Droit public", "DRP", other["id"])
    external_unit = unit("faculty", "Autre", "EXT", base=foreign_path, auth=outsider)
    year = call("POST", path + "/periods", owner, json={
        "kind": "academic_year", "name": "2026-2027", "starts_on": "2026-09-01", "ends_on": "2027-07-31",
    })
    semester = call("POST", path + "/periods", owner, json={
        "kind": "semester", "name": "Semestre 1", "starts_on": "2026-09-01", "ends_on": "2027-01-31",
        "parent_id": year["id"],
    })
    call("POST", path + "/periods", owner, status=422, json={
        "kind": "term", "name": "Hors dates", "starts_on": "2026-08-01", "ends_on": "2027-02-28",
        "parent_id": semester["id"],
    })
    call("POST", path + "/periods", owner, json={
        "kind": "term", "name": "Trimestre 1", "starts_on": "2026-10-01", "ends_on": "2026-12-31",
        "parent_id": semester["id"],
    })

    def cohort(program, name):
        return call("POST", path + "/cohorts", owner, json={
            "program_unit_id": program["id"], "academic_period_id": semester["id"],
            "name": name, "level": "BAC1",
        })

    own_cohort = cohort(prog, "Sciences BAC1")
    other_cohort = cohort(other_prog, "Droit BAC1")

    def invite(user, role, unit_id, auth):
        row = call("POST", path + "/members/invitations", owner, json={
            "account_id": user, "role": role, "unit_id": unit_id,
        })
        assert row["state"] == "invited"
        return call("POST", path + "/members/accept", auth)

    invite(faculty_id, "faculty_admin", own["id"], faculty_admin)
    member = invite(student_id, "student", other["id"], student)
    assert {r["id"] for r in call("GET", path + "/units", faculty_admin)} == {
        own["id"], dep["id"], prog["id"]}
    assert {r["id"] for r in call("GET", path + "/cohorts", faculty_admin)} == {own_cohort["id"]}
    assert student_id not in {m["account_id"] for m in call("GET", path + "/members", faculty_admin)}

    def rename(group, row, label, auth=owner, status=200, **extra):
        return call("PATCH", path + f"/{group}/{row['id']}", auth, status,
                    json={"name": label, "expected_version": row["row_version"], **extra})

    # Persisted metadata only. Structural moves and official date changes are not
    # silently accepted by these correction commands.
    new_unit = rename("units", own, "Sciences exactes", faculty_admin)
    assert new_unit["code"] == own["code"] and new_unit["parent_id"] == own["parent_id"]
    assert new_unit["row_version"] == 2
    rename("units", own, "Obsolète", faculty_admin, status=409)
    rename("units", other, "Interdit", faculty_admin, status=403)
    rename("units", other, "Interdit", student, status=403)
    rename("units", own, "Interdit", outsider, status=403)
    rename("units", external_unit, "Étranger", owner, status=422)
    rename("units", new_unit, "  ", owner, status=422)
    rename("units", new_unit, "Déplacement", owner, parent_id=other["id"], status=422)

    new_period = rename("periods", semester, "Premier semestre")
    assert new_period["starts_on"] == semester["starts_on"]
    assert new_period["ends_on"] == semester["ends_on"]
    rename("periods", semester, "Obsolète", status=409)
    rename("periods", new_period, "Interdit", faculty_admin, status=403)
    new_cohort = rename("cohorts", own_cohort, "Sciences L1", faculty_admin)
    assert new_cohort["program_unit_id"] == own_cohort["program_unit_id"]
    assert new_cohort["academic_period_id"] == own_cohort["academic_period_id"]
    rename("cohorts", own_cohort, "Obsolète", faculty_admin, status=409)
    rename("cohorts", other_cohort, "Interdit", faculty_admin, status=403)

    # Read with fresh HTTP clients, not cached response objects.
    assert next(r for r in call("GET", path + "/units", owner) if r["id"] == own["id"]) == new_unit
    assert next(r for r in call("GET", path + "/periods", owner) if r["id"] == semester["id"]) == new_period
    assert next(r for r in call("GET", path + "/cohorts", owner) if r["id"] == own_cohort["id"]) == new_cohort

    profile = call("PATCH", path, owner, json={"name": "Université révisée", "city": "Lubumbashi", "expected_version": inst["row_version"]})
    assert call("GET", path, owner)["name"] == profile["name"]
    assert profile["slug"] == inst["slug"]
    call("PATCH", path, owner, status=409, json={"name": "Obsolète", "expected_version": inst["row_version"]})

    # Prerequisite edits must move the aggregate version, preventing a
    # concurrent publication with a previously approved draft revision.
    academic = f"/academic/institutions/{inst['id']}/curricula"
    curriculum = call("POST", academic, owner, json={
        "program_unit_id": prog["id"], "effective_academic_year_id": year["id"],
        "code": "INF", "title": "Programme Sciences", "version": 1,
    })
    cur = academic + "/" + curriculum["id"]
    foreign_curriculum = call("POST", academic, owner, json={
        "program_unit_id": other_prog["id"], "effective_academic_year_id": year["id"],
        "code": "DRT", "title": "Programme droit", "version": 1,
    })
    foreign_cur = academic + "/" + foreign_curriculum["id"]
    assert {c["id"] for c in call("GET", academic, faculty_admin)} == {curriculum["id"]}
    call("GET", academic, faculty_admin, status=403, params={"program_unit_id": other_prog["id"]})
    call("GET", foreign_cur, faculty_admin, status=403)
    call("GET", foreign_cur + "/validate", faculty_admin, status=403)
    assert call("GET", cur, faculty_admin)["curriculum"]["id"] == curriculum["id"]
    assert call("GET", cur + "/validate", faculty_admin)["curriculum_id"] == curriculum["id"]
    first = call("POST", cur + "/courses", owner, json={
        "semester": 1, "ue_code": "UE1", "code": "MAT1", "title": "Mathématiques",
        "credits": 2, "total_hours": 30,
    })
    second = call("POST", cur + "/courses", owner, json={
        "semester": 2, "ue_code": "UE2", "code": "PROG2", "title": "Programmation",
        "credits": 3, "total_hours": 30,
    })
    before = call("GET", cur, owner)["curriculum"]["row_version"]
    link = {"course_id": second["id"], "required_course_id": first["id"]}
    call("POST", cur + "/prerequisites", owner, json=link)
    call("POST", cur + "/prerequisites", owner, status=422, json=link)
    call("POST", cur + "/prerequisites", owner, status=422, json={
        "course_id": first["id"], "required_course_id": second["id"],
    })
    detail = call("GET", cur, owner)
    assert detail["curriculum"]["row_version"] == before + 1
    assert len(detail["prerequisites"]) == 1
    call("POST", cur + "/publish", owner, status=422, params={"expected_version": before})
    published = call("POST", cur + "/publish", owner, params={"expected_version": before + 1})
    assert published["state"] == "published"
    call("POST", cur + "/cohorts/" + own_cohort["id"], owner)
    clone = call("POST", cur + "/clone", owner, json={"effective_academic_year_id": year["id"]})
    assert clone["version"] == 2 and clone["state"] == "draft"
    cloned_detail = call("GET", academic + "/" + clone["id"], owner)
    assert len(cloned_detail["courses"]) == 2 and len(cloned_detail["prerequisites"]) == 1
    draft_path = academic + "/" + clone["id"]
    cloned_course = next(c for c in cloned_detail["courses"] if c["code"] == "MAT1")
    cloned_link = cloned_detail["prerequisites"][0]
    draft_course_path = draft_path + "/courses/" + cloned_course["id"]
    draft_link_path = draft_path + "/prerequisites/" + cloned_link["course_id"] + "/" + cloned_link["required_course_id"]
    cv = cloned_detail["curriculum"]["row_version"]
    editable = {
        "semester": 1, "ue_code": "UE1", "code": "MAT1", "title": "Analyse",
        "credits": 2, "total_hours": 35, "expected_version": cv,
    }
    call("PATCH", draft_course_path, student, status=403, json=editable)
    call("PATCH", draft_course_path, outsider, status=403, json=editable)
    call("PATCH", cur + "/courses/" + first["id"], owner, status=422,
         json={**editable, "expected_version": published["row_version"]})
    call("PATCH", draft_path + "/courses/" + first["id"], owner, status=422, json=editable)
    revised = call("PATCH", draft_course_path, owner, json=editable)
    assert revised["id"] == cloned_course["id"] and revised["title"] == "Analyse"
    assert revised["total_hours"] == 35
    call("DELETE", draft_course_path, owner, status=422, params={"expected_version": cv})  # stale
    call("DELETE", draft_course_path, owner, status=422, params={"expected_version": cv + 1})  # referenced
    call("DELETE", draft_link_path, faculty_admin, status=403, params={"expected_version": cv + 1})
    assert call("DELETE", draft_link_path, owner, params={"expected_version": cv + 1})["removed"]
    call("DELETE", draft_link_path, owner, status=422, params={"expected_version": cv + 2})
    assert call("DELETE", draft_course_path, owner, params={"expected_version": cv + 2})["removed"]
    corrected = call("GET", draft_path, owner)
    assert corrected["curriculum"]["row_version"] == cv + 3
    assert len(corrected["courses"]) == 1 and corrected["prerequisites"] == []
    original = call("GET", cur, owner)
    assert len(original["courses"]) == 2 and len(original["prerequisites"]) == 1
    assert next(c for c in original["courses"] if c["id"] == first["id"])["title"] == "Mathématiques"
    assert call("POST", cur + "/retire", owner, params={"expected_version": published["row_version"]})["state"] == "retired"

    # Scoped member governance does not bypass the invitation or ownership rules.
    member_path = path + f"/members/{student_id}"
    call("PATCH", member_path + "/role", faculty_admin, status=403, json={"role": "teacher", "expected_version": member["row_version"]})
    suspended = call("PATCH", member_path + "/state", owner, json={"state": "suspended", "expected_version": member["row_version"]})
    call("GET", path, student, status=403)
    restored = call("PATCH", member_path + "/state", owner, json={"state": "active", "expected_version": suspended["row_version"]})
    assert call("GET", path, student)["id"] == inst["id"]
    call("PATCH", member_path + "/role", owner, status=409, json={"role": "teacher", "expected_version": member["row_version"]})
    teacher = call("PATCH", member_path + "/role", owner, json={"role": "teacher", "expected_version": restored["row_version"]})
    assert teacher["role"] == "teacher"

    suspended_profile = call("PATCH", path, owner, json={"state": "suspended", "expected_version": profile["row_version"]})
    assert suspended_profile["state"] == "suspended"
    rename("units", new_unit, "Interdit", owner, status=403)
