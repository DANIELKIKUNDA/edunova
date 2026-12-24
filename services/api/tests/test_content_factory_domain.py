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
