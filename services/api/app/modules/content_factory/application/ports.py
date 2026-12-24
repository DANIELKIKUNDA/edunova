"""What the content factory needs from the outside."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Written:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class StudyWriter(Protocol):
    def write(self, *, system_prompt: str, user_prompt: str) -> Written: ...
