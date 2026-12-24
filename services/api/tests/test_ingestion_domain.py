from datetime import UTC, datetime, timedelta

import pytest

from app.modules.ingestion.domain.model import IngestionJob, JobState, PreflightPolicy
from app.modules.ingestion.domain.policies import ensure_image_bundle_size, ensure_leased_by

NOW = datetime(2026, 1, 5, 12, tzinfo=UTC)


def job(attempt):
    return IngestionJob("j", "b", "d", JobState.LEASED, 50, attempt, 3, NOW, "w", NOW, NOW, NOW, None, None, NOW, NOW)


def test_failed_job_backs_off_then_dies():
    retry = job(2).failed("boom", NOW)
    assert (retry.state, retry.next_run_at) == (JobState.RETRY, NOW + timedelta(seconds=60))
    assert job(3).failed("boom", NOW).state == JobState.DEAD_LETTER


def test_only_the_lease_owner_acts_on_a_job():
    with pytest.raises(ValueError, match="job_not_leased_by_worker"):
        ensure_leased_by(job(1), "other")


def test_declared_type_must_match_signature():
    with pytest.raises(ValueError, match="declared_mime_mismatch"):
        PreflightPolicy().ensure_accepted_type("application/pdf", "image/png")


def test_image_bundle_is_bounded():
    with pytest.raises(ValueError, match="image_bundle_page_limit_exceeded"):
        ensure_image_bundle_size([None] * 101)
