"""Fictitious university acceptance robot using real HTTP and persisted data.

Runs under ordinary isolated SQLite tests and the Phase 21 PostgreSQL service.
No auth overrides, external provider calls, private courses or actual payments.
"""
from datetime import UTC, datetime, timedelta
import json
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.runtime import runtime


def test_university_pilot_from_setup_to_reconnect():
    suffix = uuid4().hex
    now = datetime.now(UTC)
    # The full suite shares the production rate limiter across ASGI calls.
    # Real browser journeys have their own client addresses; give this robot
    # a distinct synthetic host without replacing or disabling the limiter.
    client = TestClient(app, client=(f"university-robot-{suffix}.example.test", 50000))

    # Reproduce an exhausted neighbouring registration bucket. Its requests
    # reach the real limiter, but missing identity fields prevent account
    # creation. Use another synthetic host rather than poisoning the shared
    # default TestClient host for tests that run later.
    busy_client = TestClient(app, client=(f"registration-busy-{suffix}.example.test", 50000))
    incomplete = {
        "display_name": "Robot rate limit", "password": "Robot-Test-Password!2027",
        "device_name": "robot",
    }
    for _ in range(8):
        rejected = busy_client.post("/v1/identity/register", json=incomplete)
        assert rejected.status_code == 422
        assert rejected.json()["detail"] == "email_or_phone_required"
    limited = busy_client.post("/v1/identity/register", json=incomplete)
    assert limited.status_code == 429
    assert limited.json()["detail"] == "too_many_attempts"

    def call(method, path, headers=None, status=200, **kwargs):
        res = client.request(method, "/v1" + path, headers=headers, **kwargs)
        assert res.status_code == status, (method, path, res.status_code, res.text)
        return res.json()

    def account(role):
        result = call("POST", "/identity/register", status=201, json={
            "display_name": f"Robot {role}", "email": f"robot-{role}-{suffix}@example.test",
            "password": "Robot-Test-Password!2027", "device_name": "robot",
        })
        return result["account_id"], {"Authorization": "Bearer " + result["access_token"]}

    _, admin = account("owner")
    teacher_id, teacher = account("teacher")
    student_id, student = account("student")
    _, outsider = account("outsider")
    inst = call("POST", "/campus/institutions", admin, json={
        "name": "Université fictive Robot", "slug": "robot-" + suffix, "country_code": "CD",
    })
    iid = inst["id"]
    campus = f"/campus/institutions/{iid}"
    call("GET", campus, outsider, status=403)
    faculty = call("POST", campus + "/units", admin, json={
        "kind": "faculty", "name": "Sciences", "code": "SCI",
    })
    program = call("POST", campus + "/units", admin, json={
        "kind": "program", "name": "Informatique", "code": "INFO", "parent_id": faculty["id"],
    })
    year = call("POST", campus + "/periods", admin, json={
        "kind": "academic_year", "name": "2026-2027", "starts_on": "2026-09-01", "ends_on": "2027-07-31",
    })
    semester = call("POST", campus + "/periods", admin, json={
        "kind": "semester", "name": "S1", "starts_on": "2026-09-01", "ends_on": "2027-01-31",
        "parent_id": year["id"],
    })
    cohort = call("POST", campus + "/cohorts", admin, json={
        "program_unit_id": program["id"], "academic_period_id": year["id"], "name": "BAC1", "level": "BAC1",
    })
    invitation = call("POST", campus + "/members/invitations", admin, json={
        "account_id": teacher_id, "role": "teacher",
    })
    assert invitation["state"] == "invited"
    assert call("POST", campus + "/members/accept", teacher)["state"] == "active"
    call("POST", campus + "/units", teacher, status=403, json={
        "kind": "faculty", "name": "Non autorisée", "code": "NO",
    })

    academic = f"/academic/institutions/{iid}/curricula"
    curriculum = call("POST", academic, admin, json={
        "program_unit_id": program["id"], "effective_academic_year_id": year["id"],
        "code": "INF", "title": "Informatique BAC1",
    })
    cur = academic + "/" + curriculum["id"]
    subject = call("POST", cur + "/courses", admin, json={
        "semester": 1, "ue_code": "UE1", "code": "ALG101", "title": "Algèbre",
        "credits": 3, "total_hours": 30, "cycle": "Bachelier", "level": "BAC1",
    })
    version = call("GET", cur, admin)["curriculum"]["row_version"]
    assert call("POST", cur + "/publish", admin, params={"expected_version": version})["state"] == "published"
    assert call("POST", cur + "/cohorts/" + cohort["id"], admin)["curriculum_id"] == curriculum["id"]

    catalog = f"/admissions-catalog/institutions/{iid}/campaigns"
    campaign = call("POST", catalog, admin, json={
        "program_unit_id": program["id"], "academic_year_id": year["id"],
        "curriculum_id": curriculum["id"], "slug": "bac1", "title": "Admissions BAC1",
        "opens_at": (now-timedelta(days=1)).isoformat(), "closes_at": (now+timedelta(days=30)).isoformat(),
    })
    camp = catalog + "/" + campaign["id"]
    call("POST", camp + "/requirements", admin, json={"code": "DIPLOME", "label": "Diplôme fictif"})
    call("POST", camp + "/publish", admin, params={"expected_version": campaign["row_version"]})
    public = call("GET", f"/admissions-catalog/public/institutions/{inst['slug']}/campaigns")
    assert [x["id"] for x in public["campaigns"]] == [campaign["id"]]

    application = call("POST", "/admissions/applications", student, status=201, json={
        "campaign_id": campaign["id"], "given_names": "Étudiant", "family_name": "Fictif",
    })
    candidate = "/admissions/applications/" + application["id"]
    call("POST", candidate + "/submit", student, status=422,
         params={"expected_version": application["row_version"]})
    call("GET", candidate, outsider, status=422)
    document = call("POST", candidate + "/documents", student, data={"requirement_code": "DIPLOME"},
                    files={"file": ("fictif.pdf", b"%PDF-1.4\nrobot fictif", "application/pdf")})
    for kind in ("privacy", "application_declaration"):
        call("POST", candidate + "/consents", student, status=201, json={
            "kind": kind, "policy_version": "2026-10", "evidence": "Test exclusivement fictif",
        })
    submitted = call("POST", candidate + "/submit", student,
                     params={"expected_version": application["row_version"]})
    assert submitted["state"] == "submitted"

    admissions = f"/admission-center/institutions/{iid}"
    review = call("POST", admissions + f"/applications/{application['id']}/intake", admin)
    rev = admissions + "/reviews/" + review["id"]
    call("POST", rev + "/complete", admin, status=422, json={"expected_version": review["row_version"]})
    call("PUT", rev + "/documents/" + document["id"], admin, json={"state": "accepted"})
    review = call("POST", rev + "/complete", admin, json={"expected_version": review["row_version"]})
    review = call("POST", rev + "/decision", admin, json={
        "expected_version": review["row_version"], "decision": "admitted",
    })
    records = f"/student-records/institutions/{iid}/students"
    enrolled = call("POST", records, admin, json={"review_id": review["id"], "cohort_id": cohort["id"]})
    same = call("POST", records, admin, json={"review_id": review["id"], "cohort_id": cohort["id"]})
    assert same["id"] == enrolled["id"] and enrolled["account_id"] == student_id
    dossier = call("GET", records + "/me", student)
    assert dossier["student"]["id"] == enrolled["id"]
    assert len(dossier["registrations"]) == 1
    assert [x["curriculum_course_id"] for x in dossier["courses"]] == [subject["id"]]
    call("GET", records + "/" + enrolled["id"], outsider, status=403)

    teaching = f"/teaching/institutions/{iid}"
    course = call("POST", teaching + "/courses", admin, json={"code": "ALG101", "title": "Algèbre", "credits": 3})
    offering = call("POST", teaching + "/offerings", admin, json={
        "course_id": course["id"], "cohort_id": cohort["id"],
        "academic_period_id": semester["id"], "label": "Algèbre BAC1",
    })
    off = teaching + "/offerings/" + offering["id"]
    call("POST", off + "/teachers", admin, json={"teacher_account_id": teacher_id})
    call("GET", off, student, status=403)
    delivery = f"/academic-delivery/institutions/{iid}/offerings/{offering['id']}"
    call("POST", delivery + "/curriculum", admin, json={"curriculum_course_id": subject["id"]})
    call("POST", off + "/publish", teacher, json={"expected_version": offering["row_version"]})
    eligibility = call("GET", delivery + "/me/eligibility", student)
    assert eligibility["curriculum_course_id"] == subject["id"]
    resource = call("POST", off + "/resources", teacher, json={
        "title": "Exercice fictif", "resource_type": "link", "uri": "https://example.test/exercice",
    })
    assert call("GET", off, student)["resources"] == []
    call("POST", teaching + "/resources/" + resource["id"] + "/publish", student,
         status=403, json={"expected_version": resource["row_version"]})
    call("POST", teaching + "/resources/" + resource["id"] + "/publish", teacher,
         json={"expected_version": resource["row_version"]})
    assert [x["id"] for x in call("GET", off, student)["resources"]] == [resource["id"]]
    call("GET", off, outsider, status=403)

    finance = f"/student-finance/institutions/{iid}"
    schedule = call("POST", finance + "/schedules", admin, json={
        "program_unit_id": program["id"], "academic_year_id": year["id"],
        "name": "Barème fictif", "currency": "CDF",
    })
    sch = finance + "/schedules/" + schedule["id"]
    call("POST", sch + "/items", admin, json={"code": "INS", "label": "Inscription", "amount_minor": 30000})
    call("POST", sch + "/publish", admin)
    call("POST", sch + "/assess", admin, json={
        "student_id": enrolled["id"], "registration_id": dossier["registrations"][0]["id"],
    })
    statement = finance + f"/students/{enrolled['id']}/statement"
    assert call("GET", statement, student)["balance_minor"] == 30000

    intent_path = f"/payments/institutions/{iid}/intents"
    intent = call("POST", intent_path, {**student, "Idempotency-Key": suffix}, json={
        "student_id": enrolled["id"], "amount_minor": 10000, "currency": "CDF",
        "provider": "sandbox", "payer_msisdn": "+243990000001",
    })
    assert intent["status"] == "pending"
    assert call("GET", statement, student)["balance_minor"] == 30000
    callback = {"event_id": "robot-"+suffix, "intent_id": intent["id"], "status": "succeeded",
                "provider_reference": "robot-"+suffix, "payload": {"status": "succeeded"}}
    call("POST", "/payments/callbacks/sandbox", {"X-EduNova-Payment-Signature": "invalid"},
         status=403, json=callback)
    signature = runtime.payment_gateway_queries.sign_sandbox(
        json.dumps(callback, sort_keys=True, separators=(",", ":")).encode())
    signed = {"X-EduNova-Payment-Signature": signature}
    settled = call("POST", "/payments/callbacks/sandbox", signed, json=callback)
    assert settled["status"] == "succeeded" and settled["receipt_id"]
    assert call("POST", "/payments/callbacks/sandbox", signed, json=callback)["receipt_id"] == settled["receipt_id"]
    assert call("GET", statement, student)["balance_minor"] == 20000
    call("GET", statement, outsider, status=403)

    device = "robot-" + suffix
    call("POST", "/sync/devices", student, status=201, json={
        "device_id": device, "name": "Fictif Android", "platform": "android", "app_version": "0.58.0",
    })
    # Model a locally queued mutation and its retransmission after reconnection.
    mutation = {"mutation_id": suffix, "entity_type": "reading_progress", "entity_id": course["id"],
                "operation": "upsert", "payload": {"page": 2, "progress": .5},
                "base_version": None, "client_modified_at": now.isoformat()}
    push = {"device_id": device, "mutations": [mutation]}
    assert call("POST", "/sync/push", student, json=push)["outcomes"][0]["disposition"] == "applied"
    assert call("POST", "/sync/push", student, json=push)["outcomes"][0]["disposition"] == "duplicate"
    pulled = call("GET", "/sync/pull", student, params={"device_id": device, "cursor": 0})
    assert len(pulled["changes"]) == 1
    assert call("GET", "/sync/pull", student, params={"device_id": device, "cursor": pulled["next_cursor"]})["changes"] == []
    call("POST", "/sync/push", outsider, status=422, json=push)
