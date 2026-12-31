"""Service desk rules that concern other people or the queue."""
from app.modules.service_desk.domain.model import RequestState


def ensure_valid_assignee(may_handle):
    """A request can only be handed to someone who may treat it."""
    if not may_handle:
        raise ValueError('service_request_assignee_invalid')


def ensure_valid_queue_page(limit, offset):
    if not 1 <= limit <= 200 or offset < 0:
        raise ValueError('service_request_pagination_invalid')


def ensure_staff(may_handle):
    if not may_handle:
        raise PermissionError('service_desk_staff_required')


def only_requester_may_apply(target) -> bool:
    """A cancellation belongs to the requester; every other move belongs to the staff."""
    return target == RequestState.CANCELLED
