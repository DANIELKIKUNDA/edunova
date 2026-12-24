import pytest

from app.modules.pedagogical_intelligence.domain.model import LearningSignal
from app.modules.pedagogical_intelligence.domain.policies import PedagogicalIntelligenceService
from types import SimpleNamespace

from app.modules.pedagogical_intelligence.domain.evidence import ensure_curriculum_link, ensure_question_mapping_unchanged, quality_label


def test_aggregates_must_nest():
    with pytest.raises(ValueError, match="pedintel_invalid_counts"):
        LearningSignal("o", 2, 3).ensure_consistent()


def test_small_groups_are_not_qualified():
    report = PedagogicalIntelligenceService().analyze([LearningSignal("o", 2, 2, mean_score=10)])
    assert report.insights[0].action == "collect_more_evidence"


def test_evidence_needs_a_curriculum_link_and_a_stable_mapping():
    with pytest.raises(ValueError, match="pedintel_offering_curriculum_link_required"):
        ensure_curriculum_link(None)
    values = {"institution_id": "i", "curriculum_course_id": "c", "objective_id": "o"}
    ensure_question_mapping_unchanged(SimpleNamespace(**values), values)
    with pytest.raises(ValueError, match="pedintel_question_mapping_conflict"):
        ensure_question_mapping_unchanged(SimpleNamespace(**{**values, "objective_id": "x"}), values)


def test_small_groups_have_no_evidence_label():
    assert quality_label({"verified_auto_sum"}, False) == "suppressed"
