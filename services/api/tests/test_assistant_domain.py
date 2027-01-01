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


def test_grounding_thresholds():
    from app.modules.assistant.domain.grounding import (
        confidence_when_weakly_grounded, is_grounding_rejected, is_weakly_grounded)

    assert is_weakly_grounded(0.21) and not is_weakly_grounded(0.22)
    assert is_grounding_rejected(0.09) and not is_grounding_rejected(0.10)
    assert confidence_when_weakly_grounded(0.9, 0.05) == 0.15


def test_context_budget_and_medical_boundary():
    from app.modules.assistant.domain.medical import looks_like_personal_medical_advice
    from app.modules.assistant.domain.model import exceeds_local_context_limit
    from app.modules.assistant.domain.policies import context_tokens_for

    assert context_tokens_for(6000, 8000, 1100) == 6000
    assert context_tokens_for(6000, 2000, 1100) == 1000
    assert looks_like_personal_medical_advice("J'ai   mal à la tête")
    assert exceeds_local_context_limit(40001) and not exceeds_local_context_limit(40000)


def test_conversation_turn_knows_its_speaker():
    from app.modules.assistant.domain.model import ConversationTurn

    assert ConversationTurn("user", "q").is_from_student and not ConversationTurn("assistant", "r").is_from_student
