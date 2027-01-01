"""Files exchanged inside a campus: course documents sent by a teacher and
attachments a student adds to a TP.

Files live in the staging object storage (S3 in production, a local folder in
development). A resource or a submission only keeps the storage key, and every
download goes back through the service that checks who may read it.
"""
from __future__ import annotations

from pathlib import PurePath

CAMPUS_FILE_SCHEME = "campus-file://"

_SIGNATURES = (
    ("application/pdf", ".pdf", lambda b: b.startswith(b"%PDF-")),
    ("image/jpeg", ".jpg", lambda b: b.startswith(b"\xff\xd8\xff")),
    ("image/png", ".png", lambda b: b.startswith(b"\x89PNG\r\n\x1a\n")),
    ("image/webp", ".webp", lambda b: len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP"),
)
_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def sniff_content_type(payload: bytes) -> str | None:
    """Return the real type of an accepted file, never trusting the client's MIME."""
    for content_type, _, matches in _SIGNATURES:
        if matches(payload):
            return content_type
    return None


def safe_file_name(filename: str | None, content_type: str) -> str:
    """Keep a readable name with no folder part and an extension that matches the content."""
    name = PurePath((filename or "").replace("\\", "/")).name.strip()
    name = "".join(ch if ch.isalnum() or ch in "._- ()" else "_" for ch in name).strip(" .")
    extension = next(ext for ct, ext, _ in _SIGNATURES if ct == content_type)
    stem = name.rsplit(".", 1)[0] if "." in name else name
    stem = (stem or "document")[:120]
    return f"{stem}{extension}"


def content_type_for_key(key: str) -> str:
    suffix = PurePath(key).suffix.lower()
    return _BY_EXTENSION.get(suffix, "application/octet-stream")


def file_name_for_key(key: str) -> str:
    return PurePath(key).name


def key_under(uri_or_key: str, prefix: str) -> str | None:
    """Return the storage key when it sits under ``prefix``; None otherwise.

    A key with ``..`` or an empty part is refused, so a stored value can never
    point a download outside the folder it belongs to.
    """
    key = uri_or_key[len(CAMPUS_FILE_SCHEME):] if uri_or_key.startswith(CAMPUS_FILE_SCHEME) else uri_or_key
    if not key.startswith(prefix):
        return None
    parts = key.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        return None
    return key
