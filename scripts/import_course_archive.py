#!/usr/bin/env python3
"""Inventory a private university ZIP and feed selected files into Studio's existing ingestion API.

No AI, server-side ZIP extraction, automatic job start or publication. Python stdlib only.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
import getpass
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import stat
import sys
import tempfile
import unicodedata
from urllib.parse import urlsplit
import zipfile
import zlib

MIB = 1024 * 1024
DEFAULT_MAX_FILE = 80 * MIB  # same default as existing ingestion preflight
MAX_ARCHIVE = 8 * 1024 * MIB
MAX_CENTRAL_DIRECTORY = 32 * MIB
MAX_MEMBERS = 20_000
MAX_READ_TOTAL = 12 * 1024 * MIB
MAX_EXPANSION = 500
BLOCK = MIB
MIME_TYPES = {
    ".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".png": "image/png", ".webp": "image/webp",
}
READABLE_METHODS = {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
LEVELS = ("BAC1", "BAC2", "BAC3", "MASTER1", "MASTER2")


class ArchiveError(ValueError):
    """Safe user-facing error; avoid printing untrusted response bodies."""


def external_path(path: Path) -> Path:
    result = path.expanduser().resolve()
    if any((p / ".git").is_file() or (p / ".git" / "HEAD").is_file() for p in (result, *result.parents)):
        raise ArchiveError("Utilisez un emplacement privé hors de tout dépôt Git.")
    return result


@contextmanager
def open_archive(path: Path):
    # Bound the central directory *before* ZipFile allocates it. The CPython
    # metadata reader handles both normal and ZIP64 EOCD, without decompressing
    # members. If unavailable (unsupported Python), fail closed.
    with external_path(path).open("rb") as raw:
        if os.fstat(raw.fileno()).st_size > MAX_ARCHIVE:
            raise ArchiveError("ZIP supérieur à 8 Gio : découpez-le en plusieurs archives.")
        reader = getattr(zipfile, "_EndRecData", None)
        if reader is None:
            raise ArchiveError("Python incompatible : utilisez CPython 3.11 ou supérieur.")
        meta = reader(raw)
        if meta is None:
            raise ArchiveError("Archive ZIP invalide.")
        if meta[zipfile._ECD_DISK_NUMBER] != 0 or meta[zipfile._ECD_DISK_START] != 0:
            raise ArchiveError("Les ZIP répartis sur plusieurs volumes ne sont pas pris en charge.")
        if meta[zipfile._ECD_ENTRIES_THIS_DISK] != meta[zipfile._ECD_ENTRIES_TOTAL]:
            raise ArchiveError("Inventaire ZIP incomplet.")
        if meta[zipfile._ECD_SIZE] > MAX_CENTRAL_DIRECTORY or meta[zipfile._ECD_ENTRIES_TOTAL] > MAX_MEMBERS:
            raise ArchiveError("Inventaire ZIP trop grand (20 000 entrées / 32 Mio) : découpez l'archive.")
        raw.seek(0)
        with zipfile.ZipFile(raw) as archive:
            if len(archive.infolist()) != meta[zipfile._ECD_ENTRIES_TOTAL]:
                raise ArchiveError("Nombre d'entrées ZIP incohérent.")
            yield archive


def normalized_name(info: zipfile.ZipInfo) -> str | None:
    # ZIP permits backslash in names; treat it as a separator even on Linux.
    value = info.orig_filename.replace("\\", "/")
    # No absolute path, drive letter, NTFS ADS, control or special filename.
    parts = value.rstrip("/").split("/")
    if (not value or len(value) > 900 or any(
        p in {"", ".", ".."} or p != p.strip() or p.endswith(".")
        or any(unicodedata.category(c).startswith('C') or c in ':<>"|?*' for c in p)
        or p.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *[f"COM{i}" for i in range(1, 10)], *[f"LPT{i}" for i in range(1, 10)]}
        for p in parts
    )):
        return None
    return unicodedata.normalize("NFC", "/".join(parts))


def candidate_error(info: zipfile.ZipInfo, name: str | None, max_file: int, collisions: Counter) -> str | None:
    if name is None:
        return "unsafe_name"
    if collisions[name.casefold()] > 1:
        return "ambiguous_name"
    mode = info.external_attr >> 16
    if stat.S_IFMT(mode) not in {0, stat.S_IFREG}:
        return "special_file"
    if info.flag_bits & 1:
        return "encrypted"
    if info.compress_type not in READABLE_METHODS:
        return "unsupported_compression"
    if PurePosixPath(name).suffix.lower() not in MIME_TYPES:
        return "unsupported_type"
    if info.file_size <= 0:
        return "empty_file"
    if info.file_size > max_file:
        return "file_too_large"
    if info.file_size > MAX_EXPANSION * max(1, info.compress_size):
        return "excessive_expansion"
    return None


def detect_mime(header: bytes) -> str | None:
    if header.startswith(b"%PDF-"):
        return "application/pdf"
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if header.startswith(b"RIFF") and header[8:12] == b"WEBP":
        return "image/webp"
    return None


def hash_member(archive, info, mime, max_file, sink=None):
    digest = hashlib.sha256()
    count = 0
    with archive.open(info) as member:
        while block := member.read(BLOCK):
            if not count and detect_mime(block[:12]) != mime:
                raise ArchiveError("signature_mismatch")
            count += len(block)
            if count > max_file or count > info.file_size:
                raise ArchiveError("unexpected_expansion")
            digest.update(block)
            if sink is not None:
                sink.write(block)
    if count != info.file_size:
        raise ArchiveError("size_mismatch")
    return digest.hexdigest()


def inventory(path: Path, max_file: int = DEFAULT_MAX_FILE, progress=None) -> dict:
    rows, hashes = [], {}
    total_read = 0
    with open_archive(path) as archive:
        infos = archive.infolist()
        names = [normalized_name(i) for i in infos]
        collisions = Counter(n.casefold() for n in names if n is not None)
        if sum(i.file_size for i in infos if not i.is_dir() and i.file_size <= max_file) > MAX_READ_TOTAL:
            raise ArchiveError("Trop de données décompressées (12 Gio) : traitez plusieurs archives.")
        for index, (info, name) in enumerate(zip(infos, names), 1):
            if info.is_dir():
                continue
            row = {"id": index, "name": name or "<nom interdit>", "size_bytes": info.file_size}
            reason = candidate_error(info, name, max_file, collisions)
            if reason is None:
                mime = MIME_TYPES[PurePosixPath(name).suffix.lower()]
                total_read += info.file_size
                if total_read > MAX_READ_TOTAL:
                    raise ArchiveError("Limite de lecture décompressée atteinte.")
                try:
                    sha = hash_member(archive, info, mime, max_file)
                except ArchiveError as exc:
                    reason = str(exc)
                except (zipfile.BadZipFile, RuntimeError, EOFError, OSError, zlib.error):
                    reason = "corrupt_member"
                else:
                    row.update(sha256=sha, mime=mime)
                    if sha in hashes:
                        row.update(status="duplicate", duplicate_of=hashes[sha])
                    else:
                        row["status"] = "ready"
                        hashes[sha] = index
            if reason is not None:
                row.update(status="rejected", reason=reason)
            rows.append(row)
            if progress and (len(rows) % 25 == 0):
                progress(f"{len(rows)} fichiers examinés…")
    return {"schema_version": 1, "archive": path.name,
            "max_file_bytes": max_file, "rows": rows,
            "counts": dict(Counter(r["status"] for r in rows))}


def write_manifest(path: Path, data: dict):
    path = external_path(path)
    # No overwriting an existing reviewed inventory.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
    except Exception:
        path.unlink(missing_ok=True)
        raise


def read_manifest(path: Path) -> dict:
    with external_path(path).open("rb") as stream:
        payload = stream.read(MAX_CENTRAL_DIRECTORY + 1)
    if len(payload) > MAX_CENTRAL_DIRECTORY:
        raise ArchiveError("Inventaire trop grand.")
    data = json.loads(payload)
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("rows"), list) or len(data["rows"]) > MAX_MEMBERS:
        raise ArchiveError("Inventaire non reconnu : refaites l'inventaire.")
    return data


def select_rows(data: dict, ids: list[int]) -> list[dict]:
    by_id = {row["id"]: row for row in data["rows"]}
    if len(by_id) != len(data["rows"]) or len(ids) != len(set(ids)) or not ids:
        raise ArchiveError("Sélection vide ou ambiguë.")
    # A pilot batch is deliberately small and selected explicitly, never wildcard/all.
    if len(ids) > 100:
        raise ArchiveError("Sélectionnez au plus 100 cours par import.")
    chosen = []
    for ident in ids:
        row = by_id.get(ident)
        if (not row or row.get("status") not in {"ready", "duplicate"}
                or not re.fullmatch(r"[a-f0-9]{64}", row.get("sha256", ""))
                or row.get("mime") not in MIME_TYPES.values()
                or not isinstance(row.get("size_bytes"), int)
                or not 0 < row["size_bytes"] <= DEFAULT_MAX_FILE):
            raise ArchiveError(f"Fichier {ident} refusé ou introuvable dans l'inventaire.")
        chosen.append(row)
    if len({r["sha256"] for r in chosen}) != len(chosen):
        raise ArchiveError("Deux éléments sélectionnés contiennent le même fichier. Choisissez le bon contexte.")
    return chosen


@contextmanager
def verified_files(path: Path, rows: list[dict]):
    # Verify current ZIP metadata each time. No path is extracted to the OS.
    # Only one selected bounded file exists in temporary storage at a time.
    with open_archive(path) as archive:
        infos = archive.infolist()
        names = [normalized_name(i) for i in infos]
        collisions = Counter(n.casefold() for n in names if n is not None)
        def prepare(row, sink):
            index = row["id"] - 1
            if not 0 <= index < len(infos):
                raise ArchiveError("Archive modifiée : refaites l'inventaire.")
            info = infos[index]
            name = names[index]
            if (info.is_dir() or candidate_error(info, name, DEFAULT_MAX_FILE, collisions)
                    or row["name"] != name or row["size_bytes"] != info.file_size
                    or MIME_TYPES[PurePosixPath(name).suffix.lower()] != row["mime"]):
                raise ArchiveError("Archive modifiée : refaites l'inventaire.")
            sha = hash_member(archive, info, row["mime"], DEFAULT_MAX_FILE, sink)
            if sha != row["sha256"]:
                raise ArchiveError("Empreinte différente : refaites l'inventaire.")
        # Verify all selected sources before making any external request.
        for row in rows:
            prepare(row, None)
        def files():
            for row in rows:
                with tempfile.TemporaryFile() as stream:
                    prepare(row, stream)
                    stream.seek(0)
                    yield row, stream
        yield files()


class StudioClient:
    """Existing local Studio API: no proxies, redirects or secret logging."""
    def __init__(self, base_url: str, token: str):
        parsed = urlsplit(base_url)
        if (parsed.scheme not in {"http", "https"} or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
                or parsed.username or parsed.password or parsed.path not in {"", "/"} or parsed.query or parsed.fragment):
            raise ArchiveError("L'import pilote accepte uniquement une API EduNova locale (localhost).")
        if not token or "\n" in token or "\r" in token:
            raise ArchiveError("Jeton Studio invalide.")
        self.host, self.port, self.scheme, self.token = parsed.hostname, parsed.port, parsed.scheme, token

    def _request(self, method, path, headers=None, body=None):
        connection_type = http.client.HTTPSConnection if self.scheme == "https" else http.client.HTTPConnection
        conn = connection_type(self.host, self.port, timeout=180)
        try:
            conn.request(method, path, body=body, headers={"Authorization": "Bearer " + self.token, **(headers or {})})
            response = conn.getresponse()
            if not 200 <= response.status < 300:
                raise ArchiveError(f"Studio HTTP {response.status} : vérifiez session, droits et état du lot.")
            raw = response.read(16 * MIB + 1)
            if len(raw) > 16 * MIB:
                raise ArchiveError("Réponse Studio trop grande.")
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ArchiveError("Réponse Studio non reconnue.")
            return data
        finally:
            conn.close()

    def validate_batch(self, batch_id, level):
        if not re.fullmatch(r"[0-9a-fA-F-]{36}", batch_id):
            raise ArchiveError("Identifiant de lot invalide.")
        detail = self._request("GET", f"/v1/ingestion/batches/{batch_id}")
        batch = detail.get("batch", {})
        defaults = batch.get("defaults", {})
        if (batch.get("id") != batch_id or batch.get("state") != "draft"
                or defaults.get("risk") != "medical" or defaults.get("content_kind") != "course"
                or defaults.get("level", "").upper().replace(" ", "") != level
                or defaults.get("rights_status") not in {"authorized", "internal_only", "public_domain"}
                or not str(defaults.get("rights_note") or "").strip()):
            raise ArchiveError("Lot brouillon de cours médicaux du niveau choisi et droits documentés requis.")
        return batch

    def upload(self, batch_id, row, stream):
        boundary = secrets.token_hex(24)
        # User-visible filename, not an extraction path. Validation forbids quotes/control chars.
        filename = PurePosixPath(row["name"]).name
        prefix = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
                  f"Content-Type: {row['mime']}\r\n\r\n").encode("utf-8")
        suffix = f"\r\n--{boundary}--\r\n".encode("ascii")

        def body():
            yield prefix
            while block := stream.read(BLOCK):
                yield block
            yield suffix

        data = self._request("POST", f"/v1/ingestion/batches/{batch_id}/files",
                             {"Content-Type": f"multipart/form-data; boundary={boundary}",
                              "Content-Length": str(len(prefix) + row["size_bytes"] + len(suffix)),
                              "Idempotency-Key": "archive:" + row["sha256"]}, body())
        if (data.get("checksum_sha256") != row["sha256"] or data.get("batch_id") != batch_id
                or data.get("preflight_status") != "passed" or data.get("state") not in {"accepted", "succeeded"}):
            raise ArchiveError("Studio n'a pas accepté le document ; consulter le rapport du lot.")
        return data


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("inventory", help="Analyser sans rien importer")
    scan.add_argument("archive", type=Path)
    scan.add_argument("--output", type=Path, required=True)
    scan.add_argument("--max-file-mib", type=int, default=80, choices=range(1, 81), metavar="1..80")
    show = sub.add_parser("show", help="Afficher les identifiants dans l'inventaire")
    show.add_argument("manifest", type=Path)
    show.add_argument("--contains", default="")
    stage = sub.add_parser("stage", help="Préparer les fichiers choisis pour le Studio, sans réseau")
    stage.add_argument("archive", type=Path)
    stage.add_argument("--manifest", type=Path, required=True)
    stage.add_argument("--select", nargs="+", type=int, required=True)
    stage.add_argument("--output-dir", type=Path, required=True)
    stage.add_argument("--confirm-rights-and-no-patient-data", action="store_true")
    upload = sub.add_parser("upload", help="Importer les seuls documents autorisés d'un lot brouillon local")
    upload.add_argument("archive", type=Path)
    upload.add_argument("--manifest", type=Path, required=True)
    upload.add_argument("--select", nargs="+", type=int, required=True)
    upload.add_argument("--batch-id", required=True)
    upload.add_argument("--level", choices=LEVELS, required=True)
    upload.add_argument("--api-url", default="http://127.0.0.1:8000")
    upload.add_argument("--confirm-rights-and-no-patient-data", action="store_true",
                        help="Confirmer droits documentés et absence de données patient/personnelles")
    args = parser.parse_args(argv)
    try:
        if args.command == "inventory":
            external_path(args.output)
            data = inventory(args.archive, args.max_file_mib * MIB, lambda msg: print(msg, file=sys.stderr))
            write_manifest(args.output, data)
            print("Inventaire privé :", args.output)
            print("Prêts :", data["counts"].get("ready", 0), "| doublons :", data["counts"].get("duplicate", 0),
                  "| refusés :", data["counts"].get("rejected", 0))
            print("Aucun fichier extrait, aucun appel réseau.")
        elif args.command == "show":
            for row in read_manifest(args.manifest)["rows"]:
                if args.contains.casefold() in row["name"].casefold():
                    print(f"{row['id']:5}  {row['status']:10}  {row['name']}  {row.get('reason', '')}")
        else:
            if not args.confirm_rights_and_no_patient_data:
                raise ArchiveError("Vérifiez les droits et l'absence de données patient/personnelles avant confirmation.")
            rows = select_rows(read_manifest(args.manifest), args.select)
            with verified_files(args.archive, rows) as files:
                if args.command == "stage":
                    target = external_path(args.output_dir)
                    target.mkdir(mode=0o700)
                    try:
                        for row, stream in files:
                            # A generated prefix ensures no overwrite and preserves source identity.
                            filename = PurePosixPath(row["name"]).name
                            suffix = PurePosixPath(filename).suffix
                            dest = target / (f"{row['id']}-{row['sha256'][:12]}-" +
                                             filename.removesuffix(suffix)[:40] + suffix)
                            fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                            with os.fdopen(fd, "wb") as out:
                                shutil.copyfileobj(stream, out, BLOCK)
                            print(f"{row['id']} : préparé", flush=True)
                    except Exception:
                        # This directory was just created by this invocation.
                        shutil.rmtree(target)
                        raise
                    print("Fichiers sélectionnés préparés localement :", target)
                    print("Dans Studio, créez un lot médical brouillon du niveau concerné et importez-les.")
                    return 0
                print(f"{len(rows)} document(s) vérifiés ; destination {args.api_url}, lot {args.batch_id}.")
                if not sys.stdin.isatty():
                    raise ArchiveError("Utilisez un terminal interactif afin de masquer le jeton Studio.")
                token = getpass.getpass("Jeton d'accès Studio (non affiché) : ")
                client = StudioClient(args.api_url, token)
                client.validate_batch(args.batch_id, args.level)
                for row, stream in files:
                    result = client.upload(args.batch_id, row, stream)
                    print(f"{row['id']} : {result['state']} ({result['id']})", flush=True)
                print("Lot toujours brouillon. Ouvrez Studio pour vérifier et lancer l'ingestion manuellement.")
        return 0
    except (ArchiveError, OSError, zipfile.BadZipFile, RuntimeError, EOFError, ValueError, KeyError, TypeError,
            http.client.HTTPException, zlib.error) as exc:
        # Avoid printing raw API response, tokens or absolute names from corrupt archives.
        detail = str(exc) if isinstance(exc, ArchiveError) else type(exc).__name__
        print(f"Import interrompu : {detail}. Aucun lancement ni publication automatique.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
