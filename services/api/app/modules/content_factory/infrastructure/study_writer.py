"""Bounded adapter from a chat-completion provider to the factory's writer port."""
from __future__ import annotations

from ..application.ports import Written
from ..domain.ai_policy import (
    FactoryAiError, GenerationLimits, ensure_input_budget, ensure_remote_source_allowed,
)


class ProviderStudyWriter:
    """Remote writer. The composition root injects the global and factory gates.

    A reservation is deliberately committed before transport: a provider can
    charge a call even if it returns an error or our connection is interrupted.
    """
    def __init__(self, provider, *, daily_budget, global_budget,
                 limits: GenerationLimits, timeout_seconds: float,
                 allow_academic_medicine: bool = False, provider_fingerprint: str = ""):
        self.provider = provider
        self.daily_budget = daily_budget
        self.global_budget = global_budget
        self.limits = limits
        self.max_calls = limits.max_calls
        self.timeout_seconds = timeout_seconds
        self.allow_academic_medicine = allow_academic_medicine
        self.provider_fingerprint = provider_fingerprint

    def check_source(self, *, rights, risk, kind=None, declarations=None):
        ensure_remote_source_allowed(rights=rights, risk=risk, kind=kind,
                                     medical_enabled=self.allow_academic_medicine, declarations=declarations)

    def write(self, *, system_prompt: str, user_prompt: str) -> Written:
        ensure_input_budget(len(system_prompt.encode("utf-8")) + len(user_prompt.encode("utf-8")),
                            self.limits.max_input_bytes)
        try:
            rid = self.daily_budget.reserve(1)
        except ValueError:
            raise FactoryAiError("factory_ai_daily_budget_exhausted") from None
        except Exception:
            raise FactoryAiError("factory_ai_budget_unavailable") from None
        try:
            gid = self.global_budget.reserve(self.limits.credits_per_call)
        except Exception as exc:
            try:
                self.daily_budget.release(rid)
            except Exception:
                raise FactoryAiError("factory_ai_budget_unavailable") from None
            if isinstance(exc, ValueError):
                raise FactoryAiError("factory_ai_daily_budget_exhausted") from None
            raise FactoryAiError("factory_ai_budget_unavailable") from None
        try:
            self.daily_budget.commit(rid)
            self.global_budget.commit(gid)
        except Exception:
            # Fail closed before transport, even if one reservation was charged.
            raise FactoryAiError("factory_ai_budget_unavailable") from None
        try:
            result = self.provider.generate(system_prompt=system_prompt, user_prompt=user_prompt,
                                            max_output_tokens=self.limits.max_output_tokens)
            return Written(result.usable_text(), result.input_tokens, result.output_tokens)
        except Exception:
            # Raw provider failures can contain URLs, account data or message contents.
            raise FactoryAiError("factory_ai_provider_failed") from None
