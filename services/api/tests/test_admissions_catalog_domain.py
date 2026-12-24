"""Pure domain rules of admission campaigns."""
from datetime import UTC, datetime

import pytest

from app.modules.admissions_catalog.domain.model import AdmissionCampaign
from app.modules.admissions_catalog.domain.policies import published_campaign

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def draft(**changes):
    values = dict(program_unit_id='p', academic_year_id='y', curriculum_id='c', slug='bac-1',
                  title='Bac 1', summary='', opens_at=NOW, closes_at=datetime(2026, 2, 1, tzinfo=UTC),
                  capacity=10, application_fee_minor=0, currency='USD', contact_email=None,
                  instructions='', study_mode='online', campus_label=None, intake_label=None,
                  eligibility_summary=None, created_by='u', now=NOW)
    values.update(changes)
    return AdmissionCampaign.draft('id', 'inst', **values)


def test_campaign_dates_must_be_ordered():
    with pytest.raises(ValueError, match='admissions_invalid_dates'):
        draft(closes_at=NOW)


def test_publication_needs_requirements_and_freezes_the_campaign():
    with pytest.raises(ValueError, match='admissions_requirements_required'):
        published_campaign(draft(), [], True, NOW)
    closed = published_campaign(draft(), [type('R', (), {'required': True})()], True, NOW).closed()
    with pytest.raises(ValueError, match='admissions_campaign_not_editable'):
        closed.ensure_editable()


def test_who_manages_campaigns():
    from app.modules.admissions_catalog.domain.policies import can_manage_campaigns
    assert can_manage_campaigns('faculty_admin') and not can_manage_campaigns('teacher')
