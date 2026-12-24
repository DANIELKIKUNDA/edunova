from __future__ import annotations

import re
from dataclasses import dataclass

from ..domain.model import DocumentChunk
from ..domain.search_rules import DEFAULT_HIT_LIMIT, EXCERPT_RADIUS, excerpt_bounds, term_weight

_TOKEN = re.compile(r"[\wÀ-ÖØ-öø-ÿ]+", re.UNICODE)


@dataclass(frozen=True, slots=True)
class SearchHit:
    chunk_id: str
    score: float
    start_page: int
    end_page: int
    excerpt: str


def search_chunks(chunks: tuple[DocumentChunk, ...], query: str, *, limit: int = DEFAULT_HIT_LIMIT) -> tuple[SearchHit, ...]:
    terms = [token.casefold() for token in _TOKEN.findall(query) if len(token) > 1]
    if not terms:
        return ()
    document_frequency = {term: sum(term in _terms(chunk.text) for chunk in chunks) for term in set(terms)}
    total = max(1, len(chunks))
    hits: list[SearchHit] = []
    for chunk in chunks:
        tokens = _terms(chunk.text)
        if not tokens:
            continue
        counts = {term: tokens.count(term) for term in terms}
        if not any(counts.values()):
            continue
        score = 0.0
        for term in terms:
            score += term_weight(counts[term], len(tokens), total, document_frequency[term])
        if score <= 0:
            continue
        excerpt = _excerpt(chunk.text, terms)
        hits.append(SearchHit(chunk.id, round(score, 6), chunk.start_page, chunk.end_page, excerpt))
    hits.sort(key=lambda item: item.score, reverse=True)
    return tuple(hits[:limit])


def _terms(text: str) -> list[str]:
    return [token.casefold() for token in _TOKEN.findall(text)]


def _excerpt(text: str, terms: list[str], radius: int = EXCERPT_RADIUS) -> str:
    folded = text.casefold()
    positions = [folded.find(term) for term in terms if folded.find(term) >= 0]
    at = min(positions) if positions else 0
    start, end = excerpt_bounds(at, len(text), radius)
    prefix = "…" if start else ""
    suffix = "…" if end < len(text) else ""
    return prefix + text[start:end].strip() + suffix
