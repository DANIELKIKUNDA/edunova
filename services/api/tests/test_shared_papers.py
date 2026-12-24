"""A student's paper reaches the promotion only once the EduNova team approved it."""
from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.modules.editorial.domain.model import EditorialMember, EditorialRole
from app.runtime import runtime

client = TestClient(app)


def scan():
    """A small real image, different at each call."""
    picture = BytesIO()
    Image.new("RGB", (64, 64), tuple(uuid4().bytes[:3])).save(picture, "PNG")
    return picture.getvalue() + uuid4().bytes


def account():
    r = client.post("/v1/identity/register", json={"display_name": "Test", "email": f"{uuid4().hex}@example.test",
                                                   "password": "Shared-Papers-2026!", "device_name": "test"})
    assert r.status_code == 201, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return runtime.authenticator.authenticate(r.json()["access_token"]).account_id, headers


def share(headers, payload, level="BAC1"):
    return client.post("/v1/contributions/papers", headers=headers,
                       data={"kind": "interrogation", "title": "Interro 1", "course_label": "Biophysique",
                             "program": "Médecine", "level": level},
                       files={"file": ("interro.png", payload, "image/png")})


def test_paper_is_private_until_the_team_approves_it():
    _, student = account()
    _, other = account()
    reviewer_id, reviewer = account()
    runtime.editorial_repository.save_member(EditorialMember(account_id=reviewer_id, role=EditorialRole.REVIEWER, active=True))
    level = f"BAC1-{uuid4().hex}"
    payload = scan()

    paper = share(student, payload, level).json()
    assert paper["state"] == "pending" and "contributor_id" not in paper
    assert share(student, payload, level).json()["id"] == paper["id"]
    assert share(other, payload, level).status_code == 409

    listing = {"program": "Médecine", "level": level}
    url = f"/v1/contributions/papers/{paper['id']}/file"
    assert client.get("/v1/contributions/papers", params=listing, headers=other).json() == []
    assert client.get(url, headers=other).status_code == 404
    assert client.get("/v1/contributions/review", headers=other).status_code == 403

    approval = {"personal_data_removed": False, "expected_version": paper["row_version"]}
    review = f"/v1/contributions/review/{paper['id']}/approve"
    assert client.post(review, json=approval, headers=student).status_code == 403
    assert client.post(review, json=approval, headers=reviewer).status_code == 422
    approval["personal_data_removed"] = True
    assert client.post(review, json=approval, headers=reviewer).json()["state"] == "approved"

    assert [p["id"] for p in client.get("/v1/contributions/papers", params=listing, headers=other).json()] == [paper["id"]]
    assert client.get(url, headers=other).content == payload


def test_a_student_cannot_write_or_export_the_exam_bank():
    _, student = account()
    body = {"bank_id": "b", "course_id": "c", "kind": "single", "prompt": "?", "choices": ["a", "b"],
            "correct": ["a"], "source_text": "x"}
    assert client.post("/v1/assessment/questions", json=body, headers=student).status_code == 403
    assert client.post("/v1/assessment/question-factory/export", json={"question_ids": [], "format": "gift"},
                       headers=student).status_code == 403
