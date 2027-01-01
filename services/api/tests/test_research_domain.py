from datetime import UTC, datetime

import pytest

from app.modules.research.domain.model import ResearchKind, ResearchProject, ResearchState

NOW = datetime(2026, 10, 8, tzinfo=UTC)


def project(state):
    return ResearchProject('p', 'i', 's', 'r', ResearchKind.TFC, 'Un titre', 'sup', state, 1, NOW, NOW)


def test_defense_requires_an_approved_revision():
    with pytest.raises(ValueError, match='research_approved_revision_required'):
        project(ResearchState.IN_PROGRESS).transition('ready_for_defense', 1, 'ok', lambda: (), NOW)


def test_adjournment_leaves_the_work_open():
    work = project(ResearchState.READY_FOR_DEFENSE)
    assert work.after_defense('adjourned', NOW) is None
    assert work.after_defense('failed', NOW).state == ResearchState.DEFENDED


def test_research_staff_are_the_academic_officers():
    from app.modules.access_control.domain.catalog import DEFAULTS, Permission as P
    assert P.RESEARCH_CREATE in DEFAULTS['academic_admin'] - DEFAULTS['admin']
