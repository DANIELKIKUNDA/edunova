"""Pure measures on extracted text, independent of any extraction library."""
from __future__ import annotations

import statistics

from .model import ExtractedPage


def estimate_tokens(text: str) -> int:
    # Conservative language-agnostic estimate suitable for budgeting/chunking.
    return max(1, round(len(text) / 4)) if text else 0


def dominant_font_size(pages: tuple[ExtractedPage, ...]) -> float:
    sizes = [span.font_size for page in pages for span in page.spans if span.font_size > 0]
    return statistics.median(sizes) if sizes else 11.0
