import pytest

from app.modules.pedagogical_intelligence.domain.model import LearningSignal
from app.modules.pedagogical_intelligence.domain.policies import PedagogicalIntelligenceService


def test_aggregates_must_nest():
    with pytest.raises(ValueError, match="pedintel_invalid_counts"):
        LearningSignal("o", 2, 3).ensure_consistent()


def test_small_groups_are_not_qualified():
    report = PedagogicalIntelligenceService().analyze([LearningSignal("o", 2, 2, mean_score=10)])
    assert report.insights[0].action == "collect_more_evidence"
