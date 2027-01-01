"""What is searched in the course material and what is kept of it."""
from __future__ import annotations

import re

from .evidence import MAX_SOURCE_CHUNKS
from .model import AssistantTask, SourceChunk

MIN_QUERY_PART_CHARS = 4
MAX_QUOTED_QUERIES = 2
MAX_RETRIEVAL_QUERIES = 3
RESULTS_PER_QUERY = 8


def retrieval_queries(question: str, task: AssistantTask) -> tuple[str, ...]:
    """Small deterministic multi-query expansion without an extra paid model call."""
    normalized = " ".join(question.split()).strip()
    queries = [normalized]
    if task == AssistantTask.COMPARE:
        parts = re.split(r"\b(?:versus|vs\.?|et|avec|contre|différence entre|difference entre)\b", normalized, flags=re.I)
        for part in parts:
            part = part.strip(" ?,:;-")
            if len(part) >= MIN_QUERY_PART_CHARS and part.casefold() != normalized.casefold():
                queries.append(part)
    quoted = re.findall(r'["“”«»]([^"“”«»]{4,120})["“”«»]', normalized)
    queries.extend(quoted[:MAX_QUOTED_QUERIES])
    # Preserve order and bound retrieval fan-out.
    out = []
    for q in queries:
        if q and q.casefold() not in {x.casefold() for x in out}:
            out.append(q)
    return tuple(out[:MAX_RETRIEVAL_QUERIES])


def best_passages(results) -> tuple[SourceChunk, ...]:
    """Each passage once, at its best score, strongest first."""
    merged: dict[str, SourceChunk] = {}
    for chunk in results:
        current = merged.get(chunk.chunk_id)
        if current is None or chunk.score > current.score:
            merged[chunk.chunk_id] = chunk
    return tuple(sorted(merged.values(), key=lambda c: (-c.score, c.chunk_id))[:MAX_SOURCE_CHUNKS])
