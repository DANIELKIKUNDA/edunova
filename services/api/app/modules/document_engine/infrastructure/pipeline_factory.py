"""Composition of the document pipeline with its concrete adapters."""
from __future__ import annotations

from ..application.pipeline import PremiumDocumentPipeline
from .ocr import TesseractOcr
from .pdf import PdfTextExtractor


def build_document_pipeline(*, enable_ocr: bool = True, ocr_languages: str = "fra+eng") -> PremiumDocumentPipeline:
    ocr = TesseractOcr(ocr_languages) if enable_ocr else None
    return PremiumDocumentPipeline(pdf=PdfTextExtractor(ocr), ocr=ocr)
