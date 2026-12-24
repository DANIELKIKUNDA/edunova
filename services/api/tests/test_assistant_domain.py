import pytest

from app.modules.assistant.domain.model import AssistantRequest, ProviderResult
from app.modules.assistant.domain.policies import rank_models


def test_personal_document_needs_consent():
    with pytest.raises(ValueError, match="remote_analysis_consent_required"):
        AssistantRequest("a", "Why?").ensure_personal_analysis_allowed(True)


def test_empty_completion_is_a_failure():
    with pytest.raises(RuntimeError, match="empty_ai_response"):
        ProviderResult("  ").usable_text()


def test_routing_needs_a_provider():
    with pytest.raises(ValueError, match="no_ai_provider_configured"):
        rank_models(AssistantRequest("a", "Why?"), ())
