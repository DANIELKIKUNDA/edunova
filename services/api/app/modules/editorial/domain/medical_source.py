"""Proof of editorial source review, not a medical qualification check."""
from __future__ import annotations

import json
from .model import ContentKind, EditorialRole, EditorialState, RiskLevel, HIGH_RISK_CHECKS


def approved_medical_review(item, revision, reviews, reviewer, *, document_id, artifact_key,
                            source_checksum, requested_by):
    if (item.state not in {EditorialState.APPROVED, EditorialState.PUBLISHED}
            or item.risk != RiskLevel.MEDICAL or item.kind != ContentKind.COURSE
            or not item.rights_allow_publication or revision is None
            or revision.id != item.current_revision_id or revision.ai_generated
            or item.source_fingerprint != source_checksum or revision.source_fingerprint != source_checksum):
        return None
    relevant = [r for r in reviews if r.revision_id == revision.id]
    if not relevant:
        return None
    latest = relevant[-1]
    if (latest.decision != "approved" or latest.reviewer_id in {requested_by, revision.created_by}
            or reviewer is None or not reviewer.active or reviewer.role != EditorialRole.REVIEWER
            or reviewer.account_id != latest.reviewer_id):
        return None
    try:
        checklist = json.loads(latest.checklist_json)
        payload = json.loads(revision.payload_json)
        ingestion = payload.get("ingestion", {})
        if not all(checklist.get(key) is True for key in HIGH_RISK_CHECKS):
            return None
        if ingestion.get("document_id") != document_id or ingestion.get("artifact_key") != artifact_key:
            return None
    except (TypeError, ValueError, AttributeError):
        return None
    return {"revision_id": revision.id, "review_id": latest.id, "reviewer_id": latest.reviewer_id}
