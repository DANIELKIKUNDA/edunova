import pytest

from app.modules.document_engine.domain.model import DocumentKind
from app.modules.document_engine.domain.policies import document_kind


def test_only_pdf_and_images_are_read():
    assert document_kind("application/octet-stream", ".pdf") is DocumentKind.PDF
    with pytest.raises(ValueError, match="Unsupported document type"):
        document_kind("text/plain", ".txt")
