import pytest

from app.modules.document_engine.domain.model import DocumentKind
from app.modules.document_engine.domain.policies import document_kind
from app.modules.document_engine.domain.model import ExtractedPage, ExtractionMethod
from app.modules.document_engine.domain.policies import has_enough_native_text, merge_native_and_ocr


def test_only_pdf_and_images_are_read():
    assert document_kind("application/octet-stream", ".pdf") is DocumentKind.PDF
    with pytest.raises(ValueError, match="Unsupported document type"):
        document_kind("text/plain", ".txt")


def test_ocr_only_replaces_native_text_when_richer():
    assert not has_enough_native_text("a\nb", 3)
    ocr = ExtractedPage(1, "scanned text", (), ExtractionMethod.OCR, 0.9)
    assert merge_native_and_ocr(1, "", (), ocr) is ocr
    assert merge_native_and_ocr(1, "tiny", (), ocr).method is ExtractionMethod.HYBRID
    assert merge_native_and_ocr(1, "a much longer native text", (), ocr).text == "a much longer native text"
