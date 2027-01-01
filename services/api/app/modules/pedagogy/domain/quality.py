from __future__ import annotations

from dataclasses import dataclass

from app.modules.pedagogy.domain.model import ContentStatus
from app.shared.domain.errors import ValidationError


@dataclass(frozen=True, slots=True)
class QualityDecision:
    status: ContentStatus
    warnings: tuple[str, ...]
    score: int


class PedagogyQualityGate:
    """Deterministic guardrail before generated content reaches students."""

    MIN_BODY_CHARS = 80
    SHORT_BODY_PENALTY = 25
    UNCITED_CLAIM_PENALTY = 5
    UNCITED_PENALTY_CAP = 35
    MIN_ANSWER_EXPLANATION_CHARS = 150
    THIN_EXPLANATION_PENALTY = 15
    MEDICAL_SCORE_CAP = 89
    AUTO_APPROVAL_SCORE = 95

    def assess(
        self,
        *,
        source_count: int,
        body: str,
        factual_claim_count: int = 0,
        cited_claim_count: int = 0,
        contains_answer_key: bool = False,
        is_medical: bool = False,
    ) -> QualityDecision:
        if source_count < 1:
            raise ValidationError("content without source is forbidden")
        warnings: list[str] = []
        score = 100
        if len(body.strip()) < self.MIN_BODY_CHARS:
            warnings.append("content_too_short")
            score -= self.SHORT_BODY_PENALTY
        if factual_claim_count > 0 and cited_claim_count < factual_claim_count:
            warnings.append("uncited_claims")
            score -= min(self.UNCITED_PENALTY_CAP, (factual_claim_count - cited_claim_count) * self.UNCITED_CLAIM_PENALTY)
        if contains_answer_key and len(body.strip()) < self.MIN_ANSWER_EXPLANATION_CHARS:
            warnings.append("answer_explanation_too_thin")
            score -= self.THIN_EXPLANATION_PENALTY
        if is_medical:
            warnings.append("human_review_required_medical")
            score = min(score, self.MEDICAL_SCORE_CAP)
        status = ContentStatus.REVIEW_REQUIRED
        if score >= self.AUTO_APPROVAL_SCORE and not is_medical and not warnings:
            status = ContentStatus.APPROVED
        return QualityDecision(status=status, warnings=tuple(warnings), score=max(0, score))
