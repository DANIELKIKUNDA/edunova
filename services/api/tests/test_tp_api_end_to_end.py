"""The TP and course-file routes, through FastAPI and the real runtime (SQLite)."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext

client = TestClient(app)
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def as_(account):
    app.dependency_overrides[current_auth] = lambda: AuthContext(account_id=account)


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def campus():
    tag = uuid4().hex[:8]
    owner, teacher, students = f"tp-owner-{tag}", f"tp-teach-{tag}", [f"tp-stu{n}-{tag}" for n in range(3)]
    as_(owner)
    iid = ok(client.post("/v1/campus/institutions", json={"name": f"Université TP {tag}", "slug": f"tp-{tag}", "country_code": "CD"}))["id"]
    unit = ok(client.post(f"/v1/campus/institutions/{iid}/units", json={"kind": "program", "name": "Électricité", "code": "ELEC"}))["id"]
    period = ok(client.post(f"/v1/campus/institutions/{iid}/periods", json={"kind": "academic_year", "name": "2026-2027", "starts_on": "2026-09-01", "ends_on": "2027-07-31"}))["id"]
    cohort = ok(client.post(f"/v1/campus/institutions/{iid}/cohorts", json={"program_unit_id": unit, "academic_period_id": period, "name": "L1", "level": "L1"}))["id"]
    for account, role in [(teacher, "teacher")] + [(s, "student") for s in students]:
        as_(owner)
        ok(client.post(f"/v1/campus/institutions/{iid}/members/invitations", json={"account_id": account, "role": role}))
        as_(account)
        ok(client.post(f"/v1/campus/institutions/{iid}/members/accept"))
    as_(owner)
    for s in students:
        ok(client.post(f"/v1/campus/institutions/{iid}/cohorts/{cohort}/enrollments", json={"student_account_id": s}))
    course = ok(client.post(f"/v1/teaching/institutions/{iid}/courses", json={"code": "ALG", "title": "Algèbre"}))["id"]
    oid = ok(client.post(f"/v1/teaching/institutions/{iid}/offerings", json={"course_id": course, "cohort_id": cohort, "academic_period_id": period, "label": "Algèbre L1"}))["id"]
    ok(client.post(f"/v1/teaching/institutions/{iid}/offerings/{oid}/teachers", json={"teacher_account_id": teacher}))
    as_(teacher)
    ok(client.post(f"/v1/teaching/institutions/{iid}/offerings/{oid}/publish", json={"expected_version": 1}))
    return iid, oid, teacher, students


def test_tp_routes_from_publication_to_dashboard():
    try:
        iid, oid, teacher, (ana, ben, carl) = campus()
        base = f"/v1/assignments/institutions/{iid}"
        as_(teacher)
        roster = ok(client.get(f"{base}/offerings/{oid}/students"))
        assert sorted(r["account_id"] for r in roster) == sorted([ana, ben, carl])
        due = (datetime.now(UTC) + timedelta(days=2)).isoformat()
        tp = ok(client.post(f"{base}/offerings/{oid}/assignments", json={"title": "TP 1", "instructions": "Résoudre 2x+3=7", "due_at": due, "max_score": 10}))
        ok(client.post(f"{base}/assignments/{tp['id']}/publish", json={"expected_version": 1}))
        listing = ok(client.get(f"{base}/offerings/{oid}/assignments"))
        assert listing[0]["assignment"]["state"] == "published" and listing[0]["counts"]["not_submitted"] == 3

        as_(ana)
        mine = ok(client.get(f"{base}/offerings/{oid}/my-assignments"))
        assert mine[0]["assignment"]["id"] == tp["id"] and mine[0]["can_submit"] is True
        up = ok(client.post(f"{base}/assignments/{tp['id']}/attachments", files={"file": ("copie.pdf", PDF, "application/pdf")}))
        sub = ok(client.post(f"{base}/assignments/{tp['id']}/submissions", json={"text_content": "x=2", "attachment_refs": [up["ref"]]}))
        as_(ben)
        assert client.get(f"{base}/submissions/{sub['id']}/attachments/0").status_code == 403
        assert client.get(f"{base}/assignments/{tp['id']}/submissions").status_code == 403

        as_(teacher)
        board = ok(client.get(f"{base}/assignments/{tp['id']}/submissions"))
        assert board["counts"]["handed_in"] == 1 and board["counts"]["not_submitted"] == 2
        r = client.get(f"{base}/submissions/{sub['id']}/attachments/0")
        assert r.status_code == 200 and r.content == PDF and r.headers["content-type"] == "application/pdf"
        detail = ok(client.get(f"{base}/submissions/{sub['id']}"))
        assert detail["submission"]["text_content"] == "x=2" and detail["attachments"][0]["name"] == "copie.pdf"
        # The sandbox AI used in tests answers without JSON: the route says so and saves nothing.
        r = client.post(f"{base}/submissions/{sub['id']}/ai-grade-proposal")
        assert r.status_code == 400 and "assignment_ai" in r.text
        ok(client.post(f"{base}/submissions/{sub['id']}/validate-grade", json={"final_score": 8}))
        assert ok(client.get(f"{base}/assignments/{tp['id']}/submissions"))["counts"]["graded"] == 1
    finally:
        app.dependency_overrides.pop(current_auth, None)


def test_course_pdf_route_reaches_enrolled_students_only():
    try:
        iid, oid, teacher, (ana, ben, carl) = campus()
        as_(teacher)
        res = ok(client.post(f"/v1/teaching/institutions/{iid}/offerings/{oid}/resource-files", files={"file": ("chapitre 1.pdf", PDF, "application/pdf")}, data={"title": "Chapitre 1", "publish": "true"}))
        assert res["state"] == "published"
        as_(carl)
        detail = ok(client.get(f"/v1/teaching/institutions/{iid}/offerings/{oid}"))
        assert [r["id"] for r in detail["resources"]] == [res["id"]]
        r = client.get(f"/v1/teaching/institutions/{iid}/resources/{res['id']}/file")
        assert r.status_code == 200 and r.content == PDF and "chapitre%201.pdf" in r.headers["content-disposition"]
        as_(f"outsider-{uuid4().hex[:6]}")
        assert client.get(f"/v1/teaching/institutions/{iid}/resources/{res['id']}/file").status_code == 403
        as_(teacher)
        bad = client.post(f"/v1/teaching/institutions/{iid}/offerings/{oid}/resource-files", files={"file": ("x.pdf", b"not a pdf", "application/pdf")})
        assert bad.status_code == 400 and "type_not_allowed" in bad.text
    finally:
        app.dependency_overrides.pop(current_auth, None)
