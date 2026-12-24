import pytest

from app.modules.assistant.domain.model import AssistantRequest, ProviderResult
from app.modules.assistant.domain.policies import rank_models
from app.modules.assistant.domain.model import ModelProfile, SourceChunk
from app.modules.assistant.domain.policies import charged_within_daily_budget, ensure_valid_budget_units, relevance_score


def test_personal_document_needs_consent():
    with pytest.raises(ValueError, match="remote_analysis_consent_required"):
        AssistantRequest("a", "Why?").ensure_personal_analysis_allowed(True)


def test_empty_completion_is_a_failure():
    with pytest.raises(RuntimeError, match="empty_ai_response"):
        ProviderResult("  ").usable_text()


def test_routing_needs_a_provider():
    with pytest.raises(ValueError, match="no_ai_provider_configured"):
        rank_models(AssistantRequest("a", "Why?"), ())


def test_the_daily_budget_is_a_hard_cap():
    assert charged_within_daily_budget(8, 2, 10) == 10
    with pytest.raises(ValueError, match="ai_daily_budget_exhausted"):
        charged_within_daily_budget(8, 3, 10)
    with pytest.raises(ValueError, match="invalid_ai_budget_units"):
        ensure_valid_budget_units(-1)


def test_shared_knowledge_and_model_limits():
    with pytest.raises(ValueError, match="shared_knowledge_requires_course_id"):
        SourceChunk("c", "d", None, None, 1, 1, "text", 1.0).ensure_shareable()
    with pytest.raises(RuntimeError, match="invalid_ai_model_limits"):
        ModelProfile.ensure_usable_limits(1, 1, 1999)
    assert [relevance_score(s, 4) for s in (0, 2, 8)] == [0.01, 0.5, 1.0]
