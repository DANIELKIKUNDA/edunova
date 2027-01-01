"""When an extracted document needs a human look."""
from __future__ import annotations

from .model import DocumentQualityReport, ExtractionMethod

# The warnings below quote these limits in their French text.
MAX_EMPTY_PAGE_RATIO = 0.10
MIN_MEAN_OCR_CONFIDENCE = 0.70
# OCR often misreads formulas built with these.
MATH_SYMBOLS = ("∫", "√", "∑", "≈", "≠")


def build_quality_report(pages) -> DocumentQualityReport:
    """Page counts and the warnings that ask for a human check."""
    native = sum(p.method is ExtractionMethod.NATIVE_TEXT for p in pages)
    ocr = sum(p.method is ExtractionMethod.OCR for p in pages)
    hybrid = sum(p.method is ExtractionMethod.HYBRID for p in pages)
    empty = sum(not p.text.strip() for p in pages)
    confidences = [p.confidence for p in pages if p.confidence is not None]
    warnings: list[str] = []
    if pages and empty / len(pages) > MAX_EMPTY_PAGE_RATIO:
        warnings.append("Plus de 10 % des pages ne contiennent pas de texte exploitable.")
    if confidences and sum(confidences) / len(confidences) < MIN_MEAN_OCR_CONFIDENCE:
        warnings.append("La confiance OCR moyenne est faible; une vérification humaine est recommandée.")
    joined = "\n".join(p.text for p in pages)
    if any(symbol in joined for symbol in MATH_SYMBOLS) and (ocr or hybrid):
        warnings.append("Le document contient des symboles mathématiques et de l’OCR; les formules doivent être vérifiées.")
    mean_chars = sum(len(p.text) for p in pages) / len(pages) if pages else 0.0
    return DocumentQualityReport(
        page_count=len(pages),
        pages_native_text=native,
        pages_ocr=ocr,
        pages_hybrid=hybrid,
        empty_pages=empty,
        mean_chars_per_page=round(mean_chars, 2),
        mean_ocr_confidence=round(sum(confidences) / len(confidences), 4) if confidences else None,
        warnings=tuple(warnings),
    )
