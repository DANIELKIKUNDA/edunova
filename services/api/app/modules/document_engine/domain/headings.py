"""Which text spans are headings and how deep they sit, from their wording and font size."""
from __future__ import annotations

import re

from .model import TextSpan

MIN_TITLE_CHARS = 3
MAX_TITLE_CHARS = 110
# A punctuated line with more words than this is a sentence, not a title.
SENTENCE_MIN_EXCESS_WORDS = 8
COMPACT_TITLE_WORDS = 12
TITLE_UPPER_RATIO = 0.55
# Font sizes relative to the document's dominant size.
LARGE_FONT_RATIO = 1.18
VERY_LARGE_FONT_RATIO = 1.42
SECTION_FONT_RATIO = 1.30
CHAPTER_FONT_RATIO = 1.55
DEEPEST_LEVEL = 4

_NUMBERED = re.compile(r"^(?:(?:chapitre|chapter|partie|section)\s+)?(?:[IVXLCDM]+|\d+(?:\.\d+){0,3})[\s.\-:]+.+$", re.IGNORECASE)


def is_heading(span: TextSpan, title: str, baseline: float) -> bool:
    if not title or len(title) > MAX_TITLE_CHARS or len(title) < MIN_TITLE_CHARS:
        return False
    if title.endswith(('.', ',', ';')) and len(title.split()) > SENTENCE_MIN_EXCESS_WORDS:
        return False
    words = title.split()
    upper_ratio = sum(1 for c in title if c.isupper()) / max(1, sum(1 for c in title if c.isalpha()))
    numbered = bool(_NUMBERED.match(title))
    large = span.font_size >= baseline * LARGE_FONT_RATIO
    very_large = span.font_size >= baseline * VERY_LARGE_FONT_RATIO
    compact = len(words) <= COMPACT_TITLE_WORDS
    return very_large or numbered or (compact and large and (span.is_bold or upper_ratio >= TITLE_UPPER_RATIO))


def heading_level(title: str, size: float, baseline: float) -> int:
    match = re.match(r"^(\d+(?:\.\d+){0,3})", title)
    if match:
        return min(DEEPEST_LEVEL, match.group(1).count('.') + 1)
    lowered = title.lower()
    if lowered.startswith(("chapitre", "chapter", "partie")) or size >= baseline * CHAPTER_FONT_RATIO:
        return 1
    if size >= baseline * SECTION_FONT_RATIO:
        return 2
    return 3
