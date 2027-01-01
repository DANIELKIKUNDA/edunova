from datetime import UTC, datetime

import pytest

from app.modules.editorial.domain.model import (
    ContentKind, EditorialItem, EditorialMember, EditorialRevision, EditorialRole, EditorialSource, EditorialState,
    RightsStatus, RiskLevel,
)

NOW = datetime(2026, 1, 5, 12, tzinfo=UTC)


def item(**changes):
    values = dict(id="i", kind=ContentKind.COURSE, title="T", faculty_domain="f", program="p", level="l", semester=None,
                  state=EditorialState.IN_REVIEW, risk=RiskLevel.MEDICAL, rights_status=RightsStatus.AUTHORIZED,
                  rights_note="", source_fingerprint="", created_by="author", created_at=NOW, updated_at=NOW,
                  current_revision_id="r")
    values.update(changes)
    return EditorialItem(**values)


REVISION = EditorialRevision("r", "i", 1, "{}", "", False, None, "author", NOW)


def test_author_cannot_review_high_risk_content():
    with pytest.raises(ValueError, match="four_eyes_required"):
        item().ensure_four_eyes(REVISION, "author")


def test_approval_needs_the_full_checklist():
    with pytest.raises(ValueError, match="review_checklist_incomplete"):
        item().review_decision("d", REVISION, "rev", approve=True, comment="", checklist={}, quality_score=None,
                               now=lambda: NOW)


def test_internal_only_content_is_never_published():
    approved = item(state=EditorialState.APPROVED, rights_status=RightsStatus.INTERNAL_ONLY)
    with pytest.raises(ValueError, match="internal_only_cannot_publish"):
        approved.ensure_publishable("v1")


def test_owner_cannot_demote_themself():
    with pytest.raises(ValueError, match="owner_cannot_remove_own_owner_role"):
        EditorialMember.appoint("a", "a", EditorialRole.EDITOR, True)


def test_ocr_source_needs_a_second_person():
    source = EditorialSource("s", "i", "f", None, "0" * 64, None, None, 0.9, False, "a", NOW)
    with pytest.raises(ValueError, match="source_verification_requires_second_person"):
        source.verify("a")
    assert source.verify("b").human_verified


# --- business values held by the domain
from types import SimpleNamespace

from app.modules.editorial.domain.model import EditorialItem, RightsStatus

def test_rights_gates():
    def gates(status):
        item = SimpleNamespace(rights_status=status)
        return (EditorialItem.rights_allow_review.fget(item), EditorialItem.rights_allow_publication.fget(item))

    assert gates(RightsStatus.UNKNOWN) == (False, False)
    assert gates(RightsStatus.INTERNAL_ONLY) == (True, False)
    assert gates(RightsStatus.PUBLIC_DOMAIN) == (True, True)


def test_an_owner_may_act_in_every_editorial_role():
    from app.modules.editorial.domain.model import EditorialMember, EditorialRole
    assert EditorialMember('a', EditorialRole.OWNER).may_act_as(EditorialRole.PUBLISHER)
    assert EditorialMember('a', EditorialRole.EDITOR).may_act_as(EditorialRole.EDITOR)
    assert not EditorialMember('a', EditorialRole.EDITOR).may_act_as(EditorialRole.REVIEWER)
