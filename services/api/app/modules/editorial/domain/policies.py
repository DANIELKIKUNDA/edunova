"""Editorial rules that span several objects."""
from app.modules.editorial.domain.model import AssignmentStage, EditorialRole


def ensure_ocr_sources_verified(sources):
    for source in sources:
        if source.ocr_confidence is not None and not source.human_verified:
            raise ValueError('ocr_source_requires_human_verification')


def ensure_checksum_free(existing, item_id):
    """A source file belongs to one editorial item only."""
    if existing and existing.item_id != item_id:
        raise ValueError('duplicate_source_checksum')


_ASSIGNEE_ROLES = {
    AssignmentStage.REVIEW: {EditorialRole.REVIEWER, EditorialRole.OWNER},
    AssignmentStage.PUBLICATION: {EditorialRole.PUBLISHER, EditorialRole.OWNER},
    AssignmentStage.EDITING: {EditorialRole.EDITOR, EditorialRole.OWNER},
}


def ensure_assignee_fits_stage(member, stage):
    if not member or not member.active:
        raise ValueError('assignee_not_active')
    if member.role not in _ASSIGNEE_ROLES[stage]:
        raise ValueError('assignee_role_mismatch')
