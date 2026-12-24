"""Which files the document engine can read."""
from __future__ import annotations

from .model import DocumentKind

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}


def document_kind(mime: str, suffix: str) -> DocumentKind:
    """PDF and images only; `suffix` is expected in lower case."""
    if mime == "application/pdf" or suffix == ".pdf":
        return DocumentKind.PDF
    if mime.startswith("image/") or suffix in IMAGE_SUFFIXES:
        return DocumentKind.IMAGE
    raise ValueError(f"Unsupported document type: {mime}")
