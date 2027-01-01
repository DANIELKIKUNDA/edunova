"""Limits shared by the read and write sides of applications."""
from app.modules.applications.domain.policies import ALLOWED_DOCUMENT_TYPES, MAX_DOCUMENT_BYTES
from app.modules.applications.domain.model import MAX_UPLOAD_CHUNK_BYTES


class ApplicationPolicy:
 ALLOWED_TYPES=ALLOWED_DOCUMENT_TYPES
 MAX_BYTES=MAX_DOCUMENT_BYTES
 MAX_CHUNK_BYTES=MAX_UPLOAD_CHUNK_BYTES
