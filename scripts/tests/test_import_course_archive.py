"""Synthetic archive tests: no real course, credential, paid service or external network."""
from pathlib import Path
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.util
import io
import json
import stat
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
import zipfile
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "import_course_archive.py"
spec = importlib.util.spec_from_file_location("archive_import", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

PDF = b"%PDF-1.4\nSynthetic academic course\n%%EOF"
ANOTHER = b"%PDF-1.4\nSynthetic second course\n%%EOF"


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.archive = self.root / "medicine.zip"
        self.manifest = self.root / "inventory.json"

    def tearDown(self):
        self.temp.cleanup()

    def write_archive(self, members):
        with zipfile.ZipFile(self.archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for name, data in members:
                z.writestr(name, data)

    def cli(self, *items):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, items)], capture_output=True, text=True)

    def test_actual_cli_inventory_manifest_and_stage(self):
        self.write_archive([("BAC1/Anatomie.pdf", PDF), ("MASTER2/Physiologie.pdf", ANOTHER)])
        result = self.cli("inventory", self.archive, "--output", self.manifest)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Aucun fichier extrait, aucun appel réseau", result.stdout)
        data = json.loads(self.manifest.read_text())
        self.assertEqual(data["counts"], {"ready": 2})
        self.assertEqual(data["rows"][0]["sha256"], hashlib.sha256(PDF).hexdigest())
        stage = self.root / "stage"
        denied = self.cli("stage", self.archive, "--manifest", self.manifest, "--select", 1, "--output-dir", stage)
        self.assertEqual(denied.returncode, 2)
        self.assertFalse(stage.exists())
        ok = self.cli("stage", self.archive, "--manifest", self.manifest, "--select", 2,
                      "--output-dir", stage, "--confirm-rights-and-no-patient-data")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual([p.read_bytes() for p in stage.iterdir()], [ANOTHER])
        repeated = self.cli("stage", self.archive, "--manifest", self.manifest, "--select", 1,
                            "--output-dir", stage, "--confirm-rights-and-no-patient-data")
        self.assertEqual(repeated.returncode, 2)
        self.assertEqual([p.read_bytes() for p in stage.iterdir()], [ANOTHER])

    def test_rejects_unsafe_invalid_empty_and_duplicates(self):
        link = zipfile.ZipInfo("BAC1/link.pdf")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.write_archive([
            ("BAC1/A.pdf", PDF), ("MASTER1/copy.pdf", PDF),
            ("../escape.pdf", PDF), ("..\\escape.pdf", PDF),
            ("/absolute.pdf", PDF), ("C:/drive.pdf", PDF),
            ("BAC1/empty.pdf", b""), ("BAC1/fake.pdf", b"not a PDF"),
            ("BAC1/presentation.docx", b"PK"), (link, b"target"),
            ("BAC1/Case.pdf", PDF), ("bac1/case.pdf", ANOTHER),
            ("BAC1/CON.pdf", PDF), ("BAC1/explosion.pdf", b"%PDF-" + b"x" * 500_000),
        ])
        data = module.inventory(self.archive)
        counts = data["counts"]
        self.assertEqual(counts, {"ready": 1, "duplicate": 1, "rejected": 12})
        reasons = {row.get("reason") for row in data["rows"]}
        self.assertTrue({"unsafe_name", "empty_file", "signature_mismatch", "special_file",
                         "ambiguous_name", "unsupported_type", "excessive_expansion"} <= reasons)
        self.assertFalse((self.root.parent / "escape.pdf").exists())
        with self.assertRaises(module.ArchiveError):
            module.select_rows(data, [1, 2])

    def test_selected_changed_archive_fails_before_staging(self):
        self.write_archive([("BAC1/course.pdf", PDF)])
        module.write_manifest(self.manifest, module.inventory(self.archive))
        self.write_archive([("BAC1/course.pdf", ANOTHER)])
        dest = self.root / "stage"
        result = self.cli("stage", self.archive, "--manifest", self.manifest, "--select", 1,
                          "--output-dir", dest, "--confirm-rights-and-no-patient-data")
        self.assertEqual(result.returncode, 2)
        self.assertFalse(dest.exists())

    def test_no_inventory_or_archive_inside_git(self):
        repo = self.root / "repo"
        repo.mkdir()
        (repo / ".git").mkdir()
        (repo / ".git" / "HEAD").write_text("ref: refs/heads/main")
        self.write_archive([("A.pdf", PDF)])
        with self.assertRaises(module.ArchiveError):
            module.write_manifest(repo / "inventory.json", module.inventory(self.archive))
        with self.assertRaises(module.ArchiveError):
            module.inventory(repo / "medicine.zip")

    def test_preflight_limits_and_manifest_overwrite(self):
        self.write_archive([("A.pdf", PDF), ("B.pdf", ANOTHER)])
        with patch.object(module, "MAX_MEMBERS", 1):
            with self.assertRaises(module.ArchiveError):
                module.inventory(self.archive)
        with patch.object(module, "MAX_CENTRAL_DIRECTORY", 1):
            with self.assertRaises(module.ArchiveError):
                module.inventory(self.archive)
        data = module.inventory(self.archive, max_file=1)
        self.assertEqual(data["counts"], {"rejected": 2})
        module.write_manifest(self.manifest, data)
        with self.assertRaises(FileExistsError):
            module.write_manifest(self.manifest, data)

    def test_live_http_upload_has_bearer_and_does_not_follow_redirect(self):
        batch_id = "12345678-1234-1234-1234-123456789abc"
        self.write_archive([("BAC1/Anatomie.pdf", PDF)])
        rows = module.select_rows(module.inventory(self.archive), [1])
        requests = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def reply(self, code, value):
                raw = json.dumps(value).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            def do_GET(self):
                requests.append((self.command, self.path, self.headers["Authorization"]))
                self.reply(200, {"batch": {"id": batch_id, "state": "draft",
                         "defaults": {"risk": "medical", "content_kind": "course", "level": "BAC1",
                                      "rights_status": "internal_only", "rights_note": "Test fictif"}}})
            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                requests.append((self.command, self.path, self.headers["Authorization"], raw))
                if len(requests) > 2:
                    self.send_response(307)
                    self.send_header("Location", "https://example.org/never")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.reply(200, {"batch_id": batch_id, "id": "fake",
                          "checksum_sha256": rows[0]["sha256"],
                          "preflight_status": "passed", "state": "accepted"})
        server = HTTPServer(("127.0.0.1", 0), Handler)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            client = module.StudioClient(f"http://127.0.0.1:{server.server_port}", "synthetic-token")
            client.validate_batch(batch_id, "BAC1")
            for attempt in range(2):
                with module.verified_files(self.archive, rows) as files:
                    for row, stream in files:
                        if attempt:
                            with self.assertRaises(module.ArchiveError):
                                client.upload(batch_id, row, stream)
                        else:
                            self.assertEqual(client.upload(batch_id, row, stream)["state"], "accepted")
            self.assertEqual(len(requests), 3)
            self.assertEqual(requests[0][2], "Bearer synthetic-token")
            self.assertEqual(requests[1][2], "Bearer synthetic-token")
            self.assertIn(PDF, requests[1][3])
            self.assertEqual(requests[2][1], f"/v1/ingestion/batches/{batch_id}/files")
        finally:
            server.shutdown()
            worker.join()
            server.server_close()

    def test_upload_uses_real_contract_and_never_starts_batch(self):
        batch_id = "12345678-1234-1234-1234-123456789abc"
        self.write_archive([("BAC1/Anatomie.pdf", PDF)])
        rows = module.select_rows(module.inventory(self.archive), [1])
        client = module.StudioClient("http://127.0.0.1:8000", "fake-test-token")
        with self.assertRaises(module.ArchiveError):
            module.StudioClient("https://example.org", "test")
        requests = []
        def request(method, path, headers=None, body=None):
            requests.append((method, path))
            if method == "GET":
                return {"batch": {"id": batch_id, "state": "draft",
                                  "defaults": {"risk": "medical", "content_kind": "course", "level": "BAC1",
                                               "rights_status": "authorized", "rights_note": "Synthetic test"}}}
            payload = b"".join(body)
            self.assertEqual(headers["Idempotency-Key"], "archive:" + rows[0]["sha256"])
            self.assertEqual(int(headers["Content-Length"]), len(payload))
            self.assertIn(PDF, payload)
            return {"batch_id": batch_id, "id": "fake", "checksum_sha256": rows[0]["sha256"],
                    "preflight_status": "passed", "state": "accepted"}
        with patch.object(client, "_request", request), module.verified_files(self.archive, rows) as files:
            client.validate_batch(batch_id, "BAC1")
            for row, stream in files:
                result = client.upload(batch_id, row, stream)
                self.assertEqual(result["state"], "accepted")
            with self.assertRaises(module.ArchiveError):
                client.validate_batch(batch_id, "MASTER2")
        self.assertEqual(requests, [
            ("GET", f"/v1/ingestion/batches/{batch_id}"),
            ("POST", f"/v1/ingestion/batches/{batch_id}/files"),
            ("GET", f"/v1/ingestion/batches/{batch_id}"),
        ])


if __name__ == "__main__":
    unittest.main()
