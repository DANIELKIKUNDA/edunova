"""Conservative cost and source policy for the university pilot's remote writer."""
from __future__ import annotations

from dataclasses import dataclass
import re


REMOTE_AI_PIPELINE = "content-factory-ai-v1"
DEFAULT_MAX_CALLS = 18
DEFAULT_MAX_INPUT_BYTES = 24_000
DEFAULT_MAX_OUTPUT_TOKENS = 2_000
DEFAULT_TIMEOUT_SECONDS = 60
AI_ERRORS_REQUIRE_MANUAL_RETRY = frozenset({
    "factory_ai_daily_budget_exhausted", "factory_ai_provider_failed",
    "factory_ai_call_limit_exceeded", "factory_ai_prompt_too_large",
    "factory_ai_invalid_response", "factory_ai_source_not_authorized",
    "factory_ai_unavailable", "factory_ai_budget_unavailable",
    "factory_ai_source_changed", "factory_ai_result_unavailable", "factory_ai_lease_lost",
    "factory_ai_medical_opt_in_required", "factory_ai_medical_consent_required",
    "factory_ai_medical_source_review_required", "factory_ai_medical_review_changed",
    "factory_ai_medical_personal_data_suspected",
})
REMOTE_SOURCE_RIGHTS = frozenset({"authorized", "public_domain"})


class FactoryAiError(ValueError):
    """Public, stable and safe error code. Never include provider data."""


MEDICAL_DECLARATIONS = (
    "academic_only", "no_patient_or_personal_data", "no_individual_clinical_advice",
    "rights_and_transfer_authorized", "qualified_review_confirmed",
)
ACADEMIC_MEDICINE_PROMPT = (
    "\nMode médecine académique : uniquement une ressource pédagogique générale et non personnelle. "
    "N'inclus aucune donnée concernant une personne, aucun diagnostic, traitement ou conseil individualisé. "
    "Si l'extrait ne respecte pas cette limite, ne produis aucun contenu."
)
# Conservative screening is a second layer, not a proof of anonymisation.
# Reject even redacted clinical-record headers rather than guessing the context.
_PERSONAL_RECORD_MARKERS = (
    re.compile(r"\b(?:patient(?:e)?|malade)\s*(?:id(?:entifiant)?|n[°o]|nom|pr[eé]nom|dossier|[:=])", re.I),
    re.compile(r"\b(?:dossier\s+(?:m[eé]dical|patient)|medical\s+record|patient\s+record|patient\s+name)\b", re.I),
    re.compile(r"\b(?:date\s+de\s+naissance|birth\s+date|date\s+of\s+birth)\s*[:=]", re.I),
    re.compile(r"\b(?:nom|pr[eé]nom|adresse|t[eé]l[eé]phone|email|courriel)\s*[:=]", re.I),
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(r"(?<!\w)\+?243[\s.-]*(?:[0-9][\s.-]*){9}(?!\w)"),
)


def ensure_remote_source_allowed(*, rights, risk, kind=None, medical_enabled=False, declarations=None):
    if rights not in REMOTE_SOURCE_RIGHTS or risk not in {"standard", "medical"}:
        raise FactoryAiError("factory_ai_source_not_authorized")
    if risk == "medical":
        if kind != "course":
            raise FactoryAiError("factory_ai_source_not_authorized")
        if not medical_enabled:
            raise FactoryAiError("factory_ai_medical_opt_in_required")
        if (not isinstance(declarations, dict) or set(declarations) != set(MEDICAL_DECLARATIONS)
                or not all(declarations.get(key) is True for key in MEDICAL_DECLARATIONS)):
            raise FactoryAiError("factory_ai_medical_consent_required")


def ensure_remote_metadata_matches(metadata, item):
    if metadata["risk"] != item.risk or metadata["content_kind"] != item.kind:
        raise FactoryAiError("factory_ai_source_not_authorized")


def ensure_academic_medical_text_screened(pages):
    for page in pages:
        if any(marker.search(page["text"]) for marker in _PERSONAL_RECORD_MARKERS):
            raise FactoryAiError("factory_ai_medical_personal_data_suspected")


def ensure_same_medical_authorization(stored, current):
    if stored is None and current is None:
        return
    if not stored or not current:
        raise FactoryAiError("factory_ai_medical_review_changed")
    # Authorized timestamp records the first declaration; it is never rewritten
    # or recomputed when an operator reopens the same immutable run.
    if {k:v for k,v in stored.items() if k != "authorized_at"} != current:
        raise FactoryAiError("factory_ai_medical_review_changed")


def ensure_call_budget(calls: int, limit: int):
    if calls > limit:
        raise FactoryAiError("factory_ai_call_limit_exceeded")


def ensure_input_budget(prompt_bytes: int, maximum: int):
    if prompt_bytes > maximum:
        raise FactoryAiError("factory_ai_prompt_too_large")


@dataclass(frozen=True, slots=True)
class GenerationLimits:
    max_calls: int = DEFAULT_MAX_CALLS
    max_input_bytes: int = DEFAULT_MAX_INPUT_BYTES
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS
    credits_per_call: int = 1


def require_valid_object(value):
    if not isinstance(value, dict):
        raise FactoryAiError("factory_ai_invalid_response")
    return value


def ensure_generation_plan(section_count: int, requested, limit: int):
    # One authoring call and up to two independent checks for each section.
    checks = int("quiz" in requested) + int("exercise" in requested)
    ensure_call_budget(section_count * (1 + checks), limit)
