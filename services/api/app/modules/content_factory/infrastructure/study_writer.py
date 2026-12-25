"""Adapter from a chat-completion provider to the factory's writer port."""
from __future__ import annotations

from ..application.ports import Written

MAX_OUTPUT_TOKENS = 4000


class ProviderStudyWriter:
    def __init__(self, provider, max_output_tokens: int = MAX_OUTPUT_TOKENS):
        self.provider = provider
        self.max_output_tokens = max_output_tokens

    def write(self, *, system_prompt: str, user_prompt: str) -> Written:
        result = self.provider.generate(system_prompt=system_prompt, user_prompt=user_prompt,
                                        max_output_tokens=self.max_output_tokens)
        return Written(result.text, result.input_tokens, result.output_tokens)
