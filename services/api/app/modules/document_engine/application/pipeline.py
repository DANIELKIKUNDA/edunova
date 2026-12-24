from __future__ import annotations

import hashlib
import mimetypes
import uuid
from pathlib import Path

from ..domain.model import (
    DocumentKind,
    ProcessedDocument,
)
from ..domain.policies import document_kind
from ..domain.quality import build_quality_report
from .chunking import build_chunks
from .ports import PageOcr, PdfExtractor
from .structure import build_sections
from .questions import extract_question_candidates


class PremiumDocumentPipeline:
    """Deterministic document preparation before any generative AI step.

    The output is auditable and cacheable by SHA-256. Shared documents can be
    processed server-side; private documents use an equivalent local adapter.
    """

    def __init__(self, *, pdf: PdfExtractor, ocr: PageOcr | None = None) -> None:
        self.pdf = pdf
        self.ocr = ocr

    def process(self, path: Path, *, title: str | None = None) -> ProcessedDocument:
        path = path.resolve()
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(path)
        fingerprint = _sha256(path)
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        kind = document_kind(mime, path.suffix.lower())
        if kind is DocumentKind.PDF:
            pages, metadata = self.pdf.extract(path)
        else:
            if self.ocr is None:
                raise RuntimeError("OCR is disabled for image documents")
            pages = (self.ocr.extract(path, page_number=1),)
            metadata = {}
        sections = build_sections(pages)
        chunks = build_chunks(pages, sections)
        questions = extract_question_candidates(pages)
        quality = build_quality_report(pages)
        resolved_title = title or metadata.get("title") or path.stem
        doc_id = f"doc-{uuid.uuid5(uuid.NAMESPACE_URL, fingerprint).hex[:16]}"
        return ProcessedDocument(
            document_id=doc_id,
            fingerprint_sha256=fingerprint,
            title=resolved_title,
            kind=kind,
            pages=pages,
            sections=sections,
            chunks=chunks,
            questions=questions,
            quality=quality,
            metadata=metadata,
        )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
