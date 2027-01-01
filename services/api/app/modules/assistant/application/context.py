"""Evidence handling is domain logic (`domain.evidence`); kept here for existing importers."""
from app.modules.assistant.domain.evidence import (  # noqa: F401
    build_context, citations_for, detect_prompt_injection, diversify_chunks, evidence_confidence,
    evidence_conflicts, grounding_coverage, rerank_chunks, sanitize_source_chunks, unsupported_numeric_claims)
