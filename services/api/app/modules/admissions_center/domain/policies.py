"""Admission rules that involve more than one object."""
from collections.abc import Callable

from app.modules.admissions_center.domain.model import CLOSED_REVIEW_STATES, ReviewState


def ensure_application_can_be_taken_in(application) -> None:
    if application.state != "submitted":
        raise ValueError("admission_application_not_submitted")


def ensure_document_is_under_review(document) -> None:
    """Only a document that belongs to the file and is still active can be judged."""
    if document is None or document.state != "uploaded":
        raise ValueError("admission_document_not_active")


def ensure_campaign_has_room(campaign, admitted_count: Callable[[], int]) -> None:
    if campaign and campaign.capacity is not None and admitted_count() >= campaign.capacity:
        raise ValueError("admission_campaign_capacity_reached")


def candidate_visible_status(application, review):
    if application.state == 'withdrawn':
        return 'withdrawn', None
    if review and review.requires_correction and application.is_submitted:
        return 'submitted', None
    if review:
        return review.state.value, review.decision_reason if review.requires_correction else None
    return application.state.value, None


def review_stage(state):
    """What a file still needs: its documents checked, a decision, or nothing."""
    state = ReviewState(state)
    if state in CLOSED_REVIEW_STATES:
        return 'settled'
    return 'to_decide' if state in {ReviewState.COMPLETE, ReviewState.ELIGIBLE, ReviewState.WAITLISTED} else 'to_check'
