from __future__ import annotations
import json
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

class ReleaseState(StrEnum):
    DRAFT="draft"; SCHEDULED="scheduled"; PUBLISHED="published"; WITHDRAWN="withdrawn"
class RolloutMode(StrEnum):
    ALL="all"; PERCENTAGE="percentage"; AUDIENCE="audience"
# Editorial role values that may release content.
PUBLISHER_ROLES = frozenset({'owner', 'publisher'})
DISTRIBUTABLE_RIGHTS = frozenset({'authorized', 'public_domain', 'internal_only'})


def can_release(member) -> bool:
    return bool(member and member.active and member.role in PUBLISHER_ROLES)


def release_preflight(item, revision, item_id, revision_id) -> dict:
    """Every condition an editorial item meets before it may be released."""
    checks = [
        ('item_exists', bool(item)),
        ('revision_matches', bool(revision and revision.item_id == item_id)),
        ('editorial_published', bool(item and item.state == 'published')),
        ('published_revision_matches', bool(item and item.published_revision_id == revision_id)),
        ('rights_clear', bool(item and item.rights_status.value in DISTRIBUTABLE_RIGHTS)),
        ('academic_context', bool(item and item.faculty_domain and item.program and item.level)),
    ]
    return {'passed': all(passed for _, passed in checks),
            'checks': [{'code': code, 'passed': passed} for code, passed in checks]}


@dataclass(frozen=True)
class AcademicPlacement:
    country:str|None; institution:str|None; faculty_domain:str; program:str; curriculum_version:str|None; level:str; semester:str|None; ue:str|None; ecue:str|None; subject:str|None
@dataclass(frozen=True)
class PublicationRelease:
    id:str; editorial_item_id:str; editorial_revision_id:str; state:ReleaseState; version_label:str; placement_json:str; audience_json:str; rollout_mode:RolloutMode; rollout_percentage:int; premium_required:bool; offline_allowed:bool; scheduled_at:datetime|None; published_at:datetime|None; withdrawn_at:datetime|None; created_by:str; created_at:datetime; row_version:int=1

    @classmethod
    def draft(cls, id, item_id, revision_id, *, created_by, version_label, placement, audience,
              rollout_mode, rollout_percentage, premium_required, offline_allowed,
              scheduled_at, preflight_passed, now):
        """A release needs a passed preflight, an academic placement and a coherent rollout."""
        if not preflight_passed:
            raise ValueError('publication_preflight_failed')
        required = ('faculty_domain', 'program', 'level')
        if not isinstance(placement, dict) or any(not str(placement.get(k, '')).strip() for k in required):
            raise ValueError('invalid_academic_placement')
        if not 1 <= rollout_percentage <= 100:
            raise ValueError('invalid_rollout_percentage')
        if rollout_mode == RolloutMode.ALL and rollout_percentage != 100:
            raise ValueError('all_rollout_requires_100_percent')
        if rollout_mode == RolloutMode.AUDIENCE and not audience:
            raise ValueError('audience_rollout_requires_audience')
        if scheduled_at is not None and scheduled_at <= now:
            raise ValueError('scheduled_at_must_be_future')
        state = ReleaseState.SCHEDULED if scheduled_at else ReleaseState.DRAFT
        return cls(id, item_id, revision_id, state, version_label,
                   json.dumps(placement, sort_keys=True), json.dumps(audience or {}, sort_keys=True),
                   rollout_mode, rollout_percentage, premium_required, offline_allowed,
                   scheduled_at, None, None, created_by, now, 1)

    def _ensure_expected_version(self, expected_version):
        if expected_version is not None and self.row_version != expected_version:
            raise ValueError('concurrent_modification')

    def ensure_publishable(self, expected_version):
        self._ensure_expected_version(expected_version)
        if self.state not in {ReleaseState.DRAFT, ReleaseState.SCHEDULED}:
            raise ValueError('invalid_release_state')

    def ensure_preflight_still_passes(self, passed):
        """Rights or editorial state may have changed since the draft was created."""
        if not passed:
            raise ValueError('publication_preflight_failed_at_publish')

    def published(self, now):
        return replace(self, state=ReleaseState.PUBLISHED, published_at=now,
                       row_version=self.row_version + 1)

    def withdrawn(self, expected_version, now):
        self._ensure_expected_version(expected_version)
        if self.state != ReleaseState.PUBLISHED:
            raise ValueError('release_not_published')
        return replace(self, state=ReleaseState.WITHDRAWN, withdrawn_at=now,
                       row_version=self.row_version + 1)
@dataclass(frozen=True)
class CatalogSnapshot:
    id:str; release_id:str; manifest_sha256:str; manifest_json:str; created_at:datetime
