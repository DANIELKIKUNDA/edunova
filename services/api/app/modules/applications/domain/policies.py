"""Dossier rules that involve more than one object."""
from app.modules.applications.domain.model import ApplicationState, ConsentKind

ALLOWED_DOCUMENT_TYPES = {'application/pdf', 'image/jpeg', 'image/png', 'image/webp'}
MAX_DOCUMENT_BYTES = 12 * 1024 * 1024


def ensure_campaign_is_open(campaign, now) -> None:
    if (not campaign or campaign.state.value != 'published'
            or now < campaign.opens_at or now >= campaign.closes_at):
        raise ValueError('application_campaign_not_open')


def ensure_document_is_expected(requirements_by_code, requirement_code) -> None:
    if (requirement_code not in requirements_by_code
            or not requirements_by_code[requirement_code].document_required):
        raise ValueError('application_invalid_document_requirement')


def ensure_document_type_is_allowed(content_type) -> None:
    if content_type not in ALLOWED_DOCUMENT_TYPES:
        raise ValueError('application_document_type_not_allowed')


def ensure_document_size_is_allowed(payload) -> None:
    if not payload or len(payload) > MAX_DOCUMENT_BYTES:
        raise ValueError('application_document_size_invalid')


def ensure_content_matches_declared_type(content_type, payload) -> None:
    """The browser MIME declaration alone is not trusted."""
    signatures = {
        'application/pdf': payload.startswith(b'%PDF-'),
        'image/jpeg': payload.startswith(b'\xff\xd8\xff'),
        'image/png': payload.startswith(b'\x89PNG\r\n\x1a\n'),
        'image/webp': len(payload) >= 12 and payload[:4] == b'RIFF' and payload[8:12] == b'WEBP',
    }
    if not signatures.get(content_type, False):
        raise ValueError('application_document_signature_mismatch')


def ensure_can_be_reopened(application) -> None:
    """A missing dossier is reported like one that was never submitted."""
    if not application or application.state != ApplicationState.SUBMITTED:
        raise ValueError('application_not_submitted')


def ensure_dossier_complete(ready) -> None:
    if not ready:
        raise ValueError('application_incomplete')


def ensure_required_consents(accepted_kinds) -> None:
    if {ConsentKind.PRIVACY, ConsentKind.APPLICATION_DECLARATION} - accepted_kinds:
        raise ValueError('application_consents_required')


def ensure_application_withdrawable_after_review(admission_final: bool) -> None:
    if admission_final:
        raise ValueError('application_admission_final')


def ensure_review_document_available(application):
    if not application or not application.is_submitted:
        raise ValueError('application_not_submitted')


def ensure_document_integrity(document, observed_size, observed_sha256):
    if document.size_bytes != observed_size or document.sha256 != observed_sha256:
        raise ValueError('application_document_integrity_failed')
