"""Which model may serve a request, cheapest sufficient one first."""
from __future__ import annotations

from .medical import is_medical_domain
from .model import AssistantRequest, AssistantTask, ModelProfile, RouteDecision

# Tokens reserved for the answer, by task.
OUTPUT_TOKENS_BY_TASK = {
    AssistantTask.EXPLAIN: 1100,
    AssistantTask.SIMPLIFY: 900,
    AssistantTask.COMPARE: 1500,
    AssistantTask.QUIZ_COACH: 1200,
    AssistantTask.CHECK_ANSWER: 1400,
    AssistantTask.SOLVE_SCIENTIFIC: 1600,
    AssistantTask.GENERAL_TUTOR: 1100,
}
DEFAULT_OUTPUT_TOKENS = 1100
# Room kept in the model's window for instructions, and the smallest source context worth sending.
PROMPT_OVERHEAD_TOKENS = 800
MIN_CONTEXT_TOKENS = 1000
ANSWER_CACHE_TTL_SECONDS = 86400 * 7


def output_budget_for(task: AssistantTask) -> int:
    return OUTPUT_TOKENS_BY_TASK.get(task, DEFAULT_OUTPUT_TOKENS)


def context_tokens_for(requested: int, model_window: int, output_budget: int) -> int:
    return min(requested, max(MIN_CONTEXT_TOKENS, model_window - output_budget - PROMPT_OVERHEAD_TOKENS))


def rank_models(request: AssistantRequest, profiles: tuple[ModelProfile, ...]) -> tuple[RouteDecision, ...]:
    if not profiles:
        raise ValueError("no_ai_provider_configured")
    capability = "reasoning" if request.task in {AssistantTask.SOLVE_SCIENTIFIC, AssistantTask.CHECK_ANSWER, AssistantTask.COMPARE} else "chat"
    candidates = [p for p in profiles if p.supports(capability)]
    medical = is_medical_domain(request.subject_domain)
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
