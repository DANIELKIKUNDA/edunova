"""How far an answer may be trusted given the evidence behind it."""
from __future__ import annotations

from .model import PrivacyMode

MIN_EVIDENCE_CONFIDENCE = 0.08
# Lexical coverage of an answer by its sources.
WEAK_GROUNDING_COVERAGE = 0.22
MIN_GROUNDING_COVERAGE = 0.10
MIN_WEAK_CONFIDENCE = 0.15
UNSUPPORTED_NUMBERS_MAX_CONFIDENCE = 0.55
# Without any document there is no evidence to measure; this floor is reported.
UNSOURCED_CONFIDENCE = 0.55
# The deterministic scientific solver.
SOLVER_CONFIDENCE = 0.99


def is_evidence_too_weak(confidence: float) -> bool:
    return confidence < MIN_EVIDENCE_CONFIDENCE


def is_weakly_grounded(coverage: float) -> bool:
    return coverage < WEAK_GROUNDING_COVERAGE


def is_grounding_rejected(coverage: float) -> bool:
    """The answer is discarded and the student is not charged."""
    return coverage < MIN_GROUNDING_COVERAGE


def confidence_with_unsupported_numbers(confidence: float) -> float:
    return min(confidence, UNSUPPORTED_NUMBERS_MAX_CONFIDENCE)


def confidence_when_weakly_grounded(confidence: float, coverage: float) -> float:
    return min(confidence, max(MIN_WEAK_CONFIDENCE, coverage))


def reported_confidence(confidence: float, privacy_mode: PrivacyMode) -> float:
    return max(confidence, UNSOURCED_CONFIDENCE if privacy_mode == PrivacyMode.NO_DOCUMENT else confidence)
