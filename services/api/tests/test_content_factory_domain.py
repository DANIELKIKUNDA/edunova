from datetime import UTC, datetime

import pytest

from app.modules.content_factory.domain.model import FactoryRun, FactoryState, planned_assets
from app.modules.content_factory.domain.policies import usable_pages

NOW = datetime(2026, 1, 5, 12, tzinfo=UTC)


def test_only_known_asset_kinds():
    with pytest.raises(ValueError, match="unsupported_factory_asset"):
        planned_assets(["video"])


def test_running_work_cannot_be_cancelled():
    run = FactoryRun("r", "d", None, "a", FactoryState.QUEUED, "p", "v", "s", "{}", "[]", NOW, NOW)
    claimed = run.claimed("w", NOW, 60)
    assert claimed.attempt == 1
    with pytest.raises(ValueError, match="factory_run_processing_cannot_cancel_without_worker_ack"):
        claimed.cancelled(NOW)


def test_source_needs_text():
    with pytest.raises(ValueError, match="factory_source_has_no_usable_text"):
        usable_pages([{"text": "  "}])


def test_failed_gates_lower_the_score():
    from app.modules.content_factory.domain.model import GateSeverity, QualityGate
    from app.modules.content_factory.domain.quality import quality_score

    def gate(severity):
        return QualityGate("g", "r", "c", severity, False, "d", NOW)

    assert quality_score([gate(GateSeverity.BLOCKING), gate(GateSeverity.WARNING)]) == 67
    assert quality_score([gate(GateSeverity.BLOCKING)] * 5) == 0


def test_attempts_are_limited_and_owners_hold_every_role():
    from app.modules.content_factory.domain.policies import holds_factory_role

    run = FactoryRun("r", "d", None, "a", FactoryState.FAILED, "p", "v", "s", "{}", "[]", NOW, NOW, attempt=2)
    assert run.awaits_processing
    assert not FactoryRun("r", "d", None, "a", FactoryState.FAILED, "p", "v", "s", "{}", "[]", NOW, NOW,
                          attempt=3).awaits_processing
    assert holds_factory_role("owner", ("editor",)) and not holds_factory_role("reviewer", ("editor",))


def test_long_pages_are_cut_into_overlapping_segments():
    from app.modules.content_factory.domain.generation import generate_baseline_assets

    chunks = list(generate_baseline_assets([{"number": 1, "text": "a" * 1500}], {"rag_chunk"}))
    assert [len(c[2]["text"]) for c in chunks] == [1400, 300]


def test_run_ready_for_review():
    def run(state):
        return FactoryRun("r", "d", None, "u", state, "p", "v", "s", "{}", "[]", NOW, NOW)

    assert run(FactoryState.READY_FOR_REVIEW).is_ready_for_review and not run(FactoryState.QUEUED).is_ready_for_review
