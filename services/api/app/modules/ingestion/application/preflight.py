from __future__ import annotations

import hashlib
import io

import fitz
from PIL import Image

from ..domain.model import PreflightPolicy, PreflightReport


class PreflightValidator:
    def __init__(self, policy: PreflightPolicy | None = None) -> None:
        self.policy = policy or PreflightPolicy()

    def inspect(self, payload: bytes, *, filename: str, declared_mime_type: str | None = None) -> PreflightReport:
        self.policy.ensure_acceptable_size(payload)
        mime = self._detect(payload)
        self.policy.ensure_accepted_type(mime, declared_mime_type)
        checksum = hashlib.sha256(payload).hexdigest()
        if mime == "application/pdf":
            return self._pdf(payload, checksum)
        return self._image(payload, mime, checksum)

    @staticmethod
    def _detect(payload: bytes) -> str:
        if payload.startswith(b"%PDF-"):
            return "application/pdf"
        if payload.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if payload.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if len(payload) >= 12 and payload[:4] == b"RIFF" and payload[8:12] == b"WEBP":
            return "image/webp"
        return "application/octet-stream"

    def _pdf(self, payload: bytes, checksum: str) -> PreflightReport:
        try:
            doc = fitz.open(stream=payload, filetype="pdf")
        except Exception as exc:
            raise ValueError("invalid_pdf") from exc
        try:
            self.policy.ensure_pdf_not_encrypted(doc.needs_pass)
            pages = int(doc.page_count)
            self.policy.ensure_pdf_page_count(pages)
            return PreflightReport(
                detected_mime_type="application/pdf",
                size_bytes=len(payload),
                checksum_sha256=checksum,
                page_count=pages,
            )
        finally:
            doc.close()

    def _image(self, payload: bytes, mime: str, checksum: str) -> PreflightReport:
        try:
            with Image.open(io.BytesIO(payload)) as image:
                image.verify()
            with Image.open(io.BytesIO(payload)) as image:
                width, height = image.size
        except Exception as exc:
            raise ValueError("invalid_image") from exc
        self.policy.ensure_image_dimensions(width, height)
        return PreflightReport(
            detected_mime_type=mime,
            size_bytes=len(payload),
            checksum_sha256=checksum,
            page_count=1,
            width_px=width,
            height_px=height,
        )
