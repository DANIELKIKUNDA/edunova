"""Composition of an optional external Content Factory writer; no I/O at startup."""
from __future__ import annotations

import os
import hashlib
import json
from collections.abc import Mapping

from app.modules.assistant.infrastructure.budget import InMemoryDailyAiBudgetGate, RedisDailyAiBudgetGate
from app.modules.assistant.infrastructure.provider_config import ProviderConfigError, resolve_provider_base_url
from app.modules.assistant.infrastructure.http_provider import OpenAICompatibleProvider
from app.modules.assistant.infrastructure.resilience import CircuitBreakerProvider
from app.modules.content_factory.domain.ai_policy import (
    DEFAULT_MAX_CALLS, DEFAULT_MAX_INPUT_BYTES, DEFAULT_MAX_OUTPUT_TOKENS, DEFAULT_TIMEOUT_SECONDS, GenerationLimits,
)
from app.modules.content_factory.infrastructure.study_writer import ProviderStudyWriter


def _integer(env, name, default, low, high):
    try:
        value = int(env.get(name, default))
    except (ValueError, TypeError):
        raise ProviderConfigError(f"invalid_{name}") from None
    if not low <= value <= high:
        raise ProviderConfigError(f"invalid_{name}")
    return value


def load_content_factory_writer(env: Mapping[str, str] | None = None, *,
                                global_budget, redis_client=None, production_like: bool = False):
    source = os.environ if env is None else env
    value = lambda field: str(source.get("CONTENT_FACTORY_AI_" + field, "")).strip()
    enabled = value("ENABLED").lower()
    if enabled not in {"", "true", "false", "1", "0", "yes", "no"}:
        raise ProviderConfigError("invalid_CONTENT_FACTORY_AI_ENABLED")
    preset, url, model = value("PRESET"), value("BASE_URL"), value("MODEL")
    key_env = value("API_KEY_ENV")
    key = str(source.get(key_env, "")).strip() if key_env else value("API_KEY")
    if enabled in {"false", "0", "no"}:
        return None
    # Existing three-setting configurations remain accepted, but a missing daily
    # budget defaults to zero, so upgrading does not start new paid requests.
    if not enabled and not (url and model and key):
        return None
    if not ((preset or url) and model and key):
        raise ProviderConfigError("content_factory_ai_incomplete_configuration")
    endpoint = resolve_provider_base_url(url, preset=preset)
    limits = GenerationLimits(
        max_calls=_integer(source,"CONTENT_FACTORY_AI_MAX_CALLS_PER_RUN",DEFAULT_MAX_CALLS,1,60),
        max_input_bytes=_integer(source,"CONTENT_FACTORY_AI_MAX_INPUT_BYTES",DEFAULT_MAX_INPUT_BYTES,6000,120000),
        max_output_tokens=_integer(source,"CONTENT_FACTORY_AI_MAX_OUTPUT_TOKENS",DEFAULT_MAX_OUTPUT_TOKENS,64,16000),
        credits_per_call=_integer(source,"CONTENT_FACTORY_AI_CREDITS_PER_CALL",1,1,1000),
    )
    timeout = _integer(source,"CONTENT_FACTORY_AI_TIMEOUT_SECONDS",DEFAULT_TIMEOUT_SECONDS,5,180)
    daily = _integer(source,"CONTENT_FACTORY_AI_DAILY_CALL_LIMIT",0,0,10000)
    lease = _integer(source,"CONTENT_FACTORY_LEASE_SECONDS",3600,60,86400)
    if limits.max_calls * timeout + 60 > lease:
        raise ProviderConfigError("content_factory_ai_lease_too_short")
    if production_like and redis_client is None:
        raise ProviderConfigError("content_factory_ai_shared_budget_required")
    token_parameter = value("TOKEN_PARAMETER") or "max_tokens"
    if token_parameter not in {"max_tokens","max_completion_tokens"}:
        raise ProviderConfigError("invalid_CONTENT_FACTORY_AI_TOKEN_PARAMETER")
    omit_temperature = value("OMIT_TEMPERATURE").lower()
    if omit_temperature not in {"","true","false","1","0","yes","no"}:
        raise ProviderConfigError("invalid_CONTENT_FACTORY_AI_OMIT_TEMPERATURE")
    allow_medical = value("ALLOW_ACADEMIC_MEDICINE").lower()
    if allow_medical not in {"","true","false","1","0","yes","no"}:
        raise ProviderConfigError("invalid_CONTENT_FACTORY_AI_ALLOW_ACADEMIC_MEDICINE")
    # Bind explicit consent to the configured provider, model and transport
    # contract. Never hash or persist the key itself.
    fingerprint=hashlib.sha256(json.dumps([preset,endpoint,model,token_parameter,omit_temperature],
        separators=(",",":")).encode("utf-8")).hexdigest()
    provider = CircuitBreakerProvider(OpenAICompatibleProvider(
        name=preset or "content-factory",model=model,base_url=endpoint,api_key=key,
        timeout_seconds=timeout, token_parameter=token_parameter,
        temperature=None if omit_temperature in {"true","1","yes"} else 0.2))
    daily_gate = (RedisDailyAiBudgetGate(redis_client, daily_limit_units=daily,
                  prefix="edunova:content-factory:call-budget") if production_like else
                  InMemoryDailyAiBudgetGate(daily_limit_units=daily))
    return ProviderStudyWriter(provider, daily_budget=daily_gate, global_budget=global_budget,
                               limits=limits, timeout_seconds=timeout, allow_academic_medicine=allow_medical in {"true","1","yes"},
                               provider_fingerprint=fingerprint)
