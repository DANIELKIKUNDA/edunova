"""Check the archive CLI contract against the real Studio API, no provider calls."""
from pathlib import Path
import importlib.util
from uuid import uuid4
import zipfile

import fitz
from fastapi.testclient import TestClient
import pytest

from app.main import app
from app.runtime import runtime
from app.modules.identity.application.inputs import RegisterInput
from app.modules.editorial.domain.model import EditorialMember, EditorialRole

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "import_course_archive.py"
spec = importlib.util.spec_from_file_location("import_course_archive", SCRIPT)
archive_import = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archive_import)


def test_authorized_archive_uploads_draft_and_retries_without_duplicate(tmp_path):
    service = TestClient(app)
    account, tokens = runtime.identity_commands.register(RegisterInput(
        display_name="Archive pilot", password="StrongPass123!",
        email=f"archive-{uuid4().hex}@test.local", phone_number=None, device_name="studio"))
    runtime.editorial_repository.save_member(EditorialMember(account.id, EditorialRole.OWNER, True))
    headers = {"Authorization": f"Bearer {tokens.access_token}"}
    created = service.post("/v1/ingestion/batches", headers=headers, json={
        "name": "BAC1 synthesized archive",
        "defaults": {"content_kind": "course", "faculty_domain": "Médecine",
                     "program": "Médecine humaine", "level": "BAC1", "risk": "medical",
                     "rights_status": "internal_only", "rights_note": "Synthetic authorized fixture"}})
    assert created.status_code == 200, created.text
    batch_id = created.json()["id"]
    with fitz.open() as pdf:
        pdf.new_page().insert_text((72, 72), "Synthetic unique course " + uuid4().hex)
        payload = pdf.tobytes()
    archive = tmp_path / "fictional-medical-courses.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("BAC1/Synthetic.pdf", payload)
    rows = archive_import.select_rows(archive_import.inventory(archive), [1])

    def client_for(token):
        client = archive_import.StudioClient("http://127.0.0.1:8000", token)
        # TestClient exercises the actual ASGI API and real ingestion use case;
        # the script suite independently verifies actual loopback HTTP transport.
        def request(method, path, headers=None, body=None):
            result = service.request(method, path, headers={
                "Authorization": "Bearer " + client.token, **(headers or {})},
                content=None if body is None else b"".join(body))
            if result.status_code >= 300:
                raise archive_import.ArchiveError(f"Studio HTTP {result.status_code}")
            return result.json()
        client._request = request
        return client

    with pytest.raises(archive_import.ArchiveError, match="HTTP 401"):
        client_for("invalid-token").validate_batch(batch_id, "BAC1")
    client = client_for(tokens.access_token)
    client.validate_batch(batch_id, "BAC1")
    uploaded = []
    for _ in range(2):
        with archive_import.verified_files(archive, rows) as files:
            for row, stream in files:
                uploaded.append(client.upload(batch_id, row, stream))
    assert uploaded[0]["id"] == uploaded[1]["id"]
    detail = service.get(f"/v1/ingestion/batches/{batch_id}", headers=headers).json()
    assert detail["batch"]["state"] == "draft"
    assert len(detail["documents"]) == 1
    assert detail["documents"][0]["state"] == "accepted"
    assert detail["jobs"] == []
