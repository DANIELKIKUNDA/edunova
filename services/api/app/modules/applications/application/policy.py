"""Limits shared by the read and write sides of applications."""
from app.modules.applications.domain.policies import ALLOWED_DOCUMENT_TYPES, MAX_DOCUMENT_BYTES


class ApplicationPolicy:
 ALLOWED_TYPES=ALLOWED_DOCUMENT_TYPES
 MAX_BYTES=MAX_DOCUMENT_BYTES
