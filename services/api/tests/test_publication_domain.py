"""Pure domain rules of publication releases."""
from datetime import UTC, datetime

import pytest

from app.modules.publication.domain.model import PublicationRelease, ReleaseState, RolloutMode

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def draft(**changes):
    values = dict(created_by='u', version_label='v1',
                  placement={'faculty_domain': 'sciences', 'program': 'maths', 'level': 'bac1'},
                  audience=None, rollout_mode=RolloutMode.ALL, rollout_percentage=100,
                  premium_required=True, offline_allowed=True, scheduled_at=None,
                  preflight_passed=True, now=NOW)
    values.update(changes)
    return PublicationRelease.draft('r', 'i', 'rev', **values)


def test_full_rollout_requires_everyone():
    with pytest.raises(ValueError, match='all_rollout_requires_100_percent'):
        draft(rollout_percentage=50)


def test_only_a_published_release_can_be_withdrawn():
    with pytest.raises(ValueError, match='release_not_published'):
        draft().withdrawn(1, NOW)
    assert draft().published(NOW).withdrawn(2, NOW).state == ReleaseState.WITHDRAWN


# --- business values held by the domain
from types import SimpleNamespace

from app.modules.publication.domain.model import can_release, release_preflight

def test_release_needs_a_publisher_and_a_complete_item():
    assert can_release(SimpleNamespace(active=True, role='publisher'))
    assert not can_release(SimpleNamespace(active=True, role='editor'))
    report = release_preflight(None, None, 'i', 'r')
    assert not report['passed'] and report['checks'][0] == {'code': 'item_exists', 'passed': False}
