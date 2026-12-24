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


# --- business values held by the domain
from app.modules.pedagogical_intelligence.domain.policies import (
    prioritized_objective, sees_every_offering, suppress_small_cell, with_evidence_caution)

def test_small_cells_are_suppressed():
    signal = {'learner_count': 2, 'assessed_count': 2, 'mean_score': 40, 'failure_count': 1, 'attendance_rate': 9}
    assert suppress_small_cell(signal)['mean_score'] is None
    kept = suppress_small_cell({**signal, 'learner_count': 3, 'assessed_count': 3})
    assert kept['mean_score'] == 40 and kept['aggregate_suppressed'] is False


def test_priority_caution_and_reach():
    assert prioritized_objective({'learner_count': 4, 'assessed_count': 0})['priority'] == 'unassessed'
    insight = with_evidence_caution({'mapping_provenance': 'unknown'}, {'confidence': 'high', 'reason': 'r'})
    assert insight['confidence'] == 'low'
    assert sees_every_offering('rector') and not sees_every_offering('faculty_admin')
