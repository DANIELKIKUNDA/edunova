"""How passages are ranked for a query and how much of one is quoted."""
from __future__ import annotations

import math

DEFAULT_HIT_LIMIT = 12
# Characters quoted before the first match; twice as many follow it.
EXCERPT_RADIUS = 130
EXCERPT_AFTER_FACTOR = 2


def term_weight(occurrences: int, passage_terms: int, passages: int, passages_with_term: int) -> float:
    """TF-IDF: frequent in this passage and rare across passages weighs more."""
    tf = occurrences / passage_terms
    idf = math.log((passages + 1) / (passages_with_term + 1)) + 1
    return tf * idf


def excerpt_bounds(at: int, length: int, radius: int) -> tuple[int, int]:
    return max(0, at - radius), min(length, at + radius * EXCERPT_AFTER_FACTOR)
