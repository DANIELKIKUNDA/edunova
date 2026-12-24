"""Which model may serve a request, cheapest sufficient one first."""
from __future__ import annotations

from .model import AssistantRequest, AssistantTask, ModelProfile, RouteDecision


def rank_models(request: AssistantRequest, profiles: tuple[ModelProfile, ...]) -> tuple[RouteDecision, ...]:
    if not profiles:
        raise ValueError("no_ai_provider_configured")
    capability = "reasoning" if request.task in {AssistantTask.SOLVE_SCIENTIFIC, AssistantTask.CHECK_ANSWER, AssistantTask.COMPARE} else "chat"
    candidates = [p for p in profiles if p.supports(capability)]
    medical = request.subject_domain.casefold() in {"medicine", "medical", "médecine"}
    if medical:
        high_reliability = [p for p in candidates if p.supports("high_reliability")]
        if high_reliability:
            candidates = high_reliability
    if not candidates:
        raise ValueError("no_compatible_ai_model")
    min_quality = 2 if capability == "reasoning" or medical else 1
    eligible = [p for p in candidates if p.quality_tier >= min_quality] or candidates
    ordered = sorted(eligible, key=lambda p: (p.cost_units, -p.quality_tier, p.provider, p.model))
    return tuple(
        RouteDecision(
            profile=profile,
            reason=f"{capability};quality>={min_quality};cost-first;rank={index+1}",
            credits=max(1, profile.cost_units),
        )
        for index, profile in enumerate(ordered)
    )


def choose_model(request: AssistantRequest, profiles: tuple[ModelProfile, ...]) -> RouteDecision:
    return rank_models(request, profiles)[0]


def ensure_valid_budget_units(units: int) -> None:
    if units < 0:
        raise ValueError("invalid_ai_budget_units")


def charged_within_daily_budget(used: int, units: int, daily_limit: int) -> int:
    """The new daily total; spending past the cap is refused."""
    if used + units > daily_limit:
        raise ValueError("ai_daily_budget_exhausted")
    return used + units


def relevance_score(score: float, best_score: float) -> float:
    """Rank relative to the best hit, kept between 0.01 and 1."""
    return min(1.0, max(0.01, score / best_score))
