"""Rules that confront a recorded intent with what a caller or provider says."""
from app.modules.payment_gateway.domain.model import PaymentStatus


def ensure_same_request(intent, student_id, amount_minor, currency, provider, payer_msisdn) -> None:
    """An idempotency key replays one request only."""
    if ((intent.student_id, intent.amount_minor, intent.currency, intent.provider, intent.payer_msisdn)
            != (student_id, amount_minor, currency, provider, payer_msisdn)):
        raise ValueError('payment_idempotency_conflict')


def callback_already_settled(intent, status) -> bool:
    """True when a success is repeated; a final state can never be contradicted."""
    if intent.status == PaymentStatus.SUCCEEDED:
        if status != 'succeeded':
            raise ValueError('payment_terminal_status_conflict')
        return True
    if intent.status != PaymentStatus.PENDING:
        raise ValueError('payment_terminal_status_conflict')
    return False


def ensure_same_event(recorded, intent_id, payload_sha256) -> None:
    """A provider event id is replayed only with the same intent and payload."""
    if recorded.payment_intent_id != intent_id or recorded.payload_sha256 != payload_sha256:
        raise PermissionError('payment_provider_event_replay_conflict')


def ensure_event_processed(recorded) -> None:
    """A recorded but unfinished event cannot be acknowledged as settled."""
    if not recorded.processed:
        raise ValueError('payment_provider_event_unprocessed')


def ensure_pollable(intent, provider_status) -> None:
    if intent.status != PaymentStatus.PENDING:
        raise ValueError('payment_poll_terminal_intent')
    if provider_status not in {'pending', 'succeeded', 'failed', 'not_found'}:
        raise ValueError('payment_provider_status_invalid')

PAYMENT_OPERATIONS_READ_ROLES = frozenset({"owner","rector","admin","finance_officer","academic_admin","auditor"})
