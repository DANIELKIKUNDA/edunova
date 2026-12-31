"""Admission rules that involve more than one object."""
from collections.abc import Callable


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


# Who handles application files, and who may convene a committee to decide them.
# The registrar prepares the files; deciding belongs to the academic authority.
FILE_HANDLER_ROLES = frozenset({'owner', 'rector', 'admin', 'academic_admin', 'faculty_admin', 'registrar'})
DECIDER_ROLES = frozenset({'owner', 'rector', 'admin', 'academic_admin'})


def is_faculty_scoped(role):
    return role == 'faculty_admin'


def candidate_visible_status(application, review):
    if application.state == 'withdrawn':
        return 'withdrawn', None
    if review and review.requires_correction and application.is_submitted:
        return 'submitted', None
    if review:
        return review.state.value, review.decision_reason if review.requires_correction else None
    return application.state.value, None

COMMITTEE_VOTER_ROLES = (FILE_HANDLER_ROLES - {'registrar'}) | {'teacher'}


def is_eligible_member(member, roles):
    return member.state == 'active' and member.role in roles


def is_file_handler(role):
    return role in FILE_HANDLER_ROLES


def can_decide(role):
    return role in DECIDER_ROLES
