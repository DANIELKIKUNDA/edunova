"""Labels people type by hand (faculty, promotion) compared without accents, spaces or case."""
from __future__ import annotations

import unicodedata


def label_key(label: str) -> str:
    plain = unicodedata.normalize("NFKD", label)
    return "".join(c for c in plain.casefold() if c.isalnum())
