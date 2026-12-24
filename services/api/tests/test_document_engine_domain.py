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


def test_question_confidence_and_headings():
    from app.modules.document_engine.domain.headings import heading_level
    from app.modules.document_engine.domain.question_rules import looks_like_heading, question_confidence

    assert question_confidence("1", "Why?") == 0.97
    assert question_confidence("IV", "x" * 701) == 0.76
    assert looks_like_heading("PARTIE DEUX") and not looks_like_heading("a normal sentence")
    assert heading_level("1.2.3 Title", 10, 10) == 3 and heading_level("Intro", 16, 10) == 1


def test_many_empty_pages_are_flagged():
    from app.modules.document_engine.domain.quality import build_quality_report

    report = build_quality_report((ExtractedPage(1, "text"), ExtractedPage(2, "")))
    assert report.empty_pages == 1 and len(report.warnings) == 1
