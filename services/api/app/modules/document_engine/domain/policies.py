"""Which files the document engine can read."""
from __future__ import annotations

from .model import DocumentKind, ExtractedPage, ExtractionMethod, TextSpan

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}
# Size of a retrieval passage, and how much of the previous one it repeats.
CHUNK_TARGET_CHARS = 3200
CHUNK_OVERLAP_CHARS = 420


def document_kind(mime: str, suffix: str) -> DocumentKind:
    """PDF and images only; `suffix` is expected in lower case."""
    if mime == "application/pdf" or suffix == ".pdf":
        return DocumentKind.PDF
    if mime.startswith("image/") or suffix in IMAGE_SUFFIXES:
        return DocumentKind.IMAGE
    raise ValueError(f"Unsupported document type: {mime}")


def has_enough_native_text(text: str, threshold_chars: int) -> bool:
    """Below this a PDF page is treated as a scan and sent to OCR."""
    return len(text.replace("\n", "").strip()) >= threshold_chars


def merge_native_and_ocr(number: int, native_text: str, spans: tuple[TextSpan, ...],
                         ocr_page: ExtractedPage) -> ExtractedPage:
    """Keep the richer text; when both sources contributed the page is marked hybrid."""
    if not (native_text and ocr_page.text):
        return ocr_page
    if len(ocr_page.text) < len(native_text):
        return ExtractedPage(number, native_text, spans, ExtractionMethod.HYBRID, ocr_page.confidence)
    if ocr_page.method is ExtractionMethod.OCR:
        return ExtractedPage(ocr_page.number, ocr_page.text, spans, ExtractionMethod.HYBRID, ocr_page.confidence)
    return ocr_page
