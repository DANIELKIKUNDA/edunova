"""Write side of assistant: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional

from dataclasses import replace

from app.modules.assistant.domain.evidence import (
    build_context,
    citations_for,
    detect_prompt_injection,
    evidence_confidence,
    evidence_conflicts,
    grounding_coverage,
    unsupported_numeric_claims,
)
from app.modules.assistant.application.prompts import PROMPT_VERSION, SYSTEM_PROMPT, max_output_tokens, user_prompt
from app.modules.assistant.domain.policies import ANSWER_CACHE_TTL_SECONDS, context_tokens_for, rank_models
from app.modules.assistant.domain.grounding import (
    SOLVER_CONFIDENCE,
    confidence_when_weakly_grounded,
    confidence_with_unsupported_numbers,
    is_evidence_too_weak,
    is_grounding_rejected,
    is_weakly_grounded,
    reported_confidence,
)
from app.modules.assistant.domain.medical import is_medical_domain, looks_like_personal_medical_advice
from app.modules.assistant.domain.retrieval import RESULTS_PER_QUERY, best_passages, retrieval_queries
from app.modules.assistant.application.ports import AssistantCache, CreditGate, GlobalAiBudgetGate, KnowledgeRetriever, LlmProvider, ModelCatalog, ScientificSolver
from app.modules.assistant.domain.model import MAX_LOCAL_CHUNKS, AssistantAnswer, AssistantRequest, AssistantTask, PrivacyMode, SourceChunk


class AssistantCommands:
    def __init__(self, unit_of_work, *,
        retriever: KnowledgeRetriever,
        providers: dict[tuple[str, str], LlmProvider],
        models: ModelCatalog,
        cache: AssistantCache,
        credits: CreditGate,
        scientific_solver: ScientificSolver,
        global_budget: GlobalAiBudgetGate | None = None,
        allow_personal_remote: bool = True,) -> None:
        self.unit_of_work = unit_of_work
        self.retriever = retriever
        self.providers = providers
        self.models = models
        self.cache = cache
        self.credits = credits
        self.scientific_solver = scientific_solver
        self.global_budget = global_budget
        self.allow_personal_remote = allow_personal_remote
    def answer(self, request: AssistantRequest) -> AssistantAnswer:
        question = request.validated_question()

        # Force the deployed prompt contract into cache/audit identity.
        request = replace(request, prompt_version=PROMPT_VERSION)

        # Deterministic math first: no model, no AI credit.
        if request.task == AssistantTask.SOLVE_SCIENTIFIC:
            solved = self.scientific_solver.solve(question)
            if solved:
                return AssistantAnswer(
                    text=solved,
                    citations=(),
                    grounded=True,
                    confidence=SOLVER_CONFIDENCE,
                    abstained=False,
                    provider="sympy",
                    model="deterministic",
                    credits_charged=0,
                    route_reason="deterministic_scientific_solver",
                    grounding_coverage=1.0,
                    source_count=0,
                    prompt_version=PROMPT_VERSION,
                )

        medical_domain = is_medical_domain(request.subject_domain)
        if medical_domain and looks_like_personal_medical_advice(question):
            return AssistantAnswer(
                text="EduNova peut expliquer le contenu médical à des fins d’étude, mais ne fournit pas de diagnostic ni de traitement personnel. Reformule la question comme une notion de cours ou, pour un problème de santé réel, consulte un professionnel de santé.",
                citations=(), grounded=False, confidence=0.0, abstained=True, credits_charged=0,
                route_reason="personal_medical_advice_boundary", prompt_version=PROMPT_VERSION,
            )
        if medical_domain and request.privacy_mode == PrivacyMode.NO_DOCUMENT:
            return AssistantAnswer(
                text="Pour une question médicale, EduNova exige une source de cours ou un document explicite avant de produire une explication pédagogique.",
                citations=(), grounded=False, confidence=0.0, abstained=True, credits_charged=0,
                route_reason="medical_source_required", prompt_version=PROMPT_VERSION,
            )

        chunks = self._resolve_context(request)
        safety_flags = tuple((*detect_prompt_injection(chunks), *evidence_conflicts(chunks)))
        context, selected = build_context(chunks, max_tokens=request.max_context_tokens, query=question)
        confidence = evidence_confidence(selected)

        if request.requires_sources and not selected:
            return AssistantAnswer(
                text="Je n’ai pas assez d’éléments dans le cours sélectionné pour répondre de façon fiable. Ajoute le document concerné ou précise le chapitre.",
                citations=(), grounded=False, confidence=0.0, abstained=True,
                safety_flags=safety_flags, credits_charged=0, route_reason="abstain_no_evidence",
                grounding_coverage=0.0, source_count=0, prompt_version=PROMPT_VERSION,
            )
        if request.requires_sources and is_evidence_too_weak(confidence):
            return AssistantAnswer(
                text="Les passages retrouvés sont trop faibles pour produire une réponse fiable. Je préfère ne pas inventer.",
                citations=citations_for(selected), grounded=False, confidence=confidence, abstained=True,
                safety_flags=safety_flags, credits_charged=0, route_reason="abstain_low_evidence",
                grounding_coverage=0.0, source_count=len(selected), prompt_version=PROMPT_VERSION,
            )

        source_fingerprints = tuple(c.source_fingerprint or c.document_id for c in selected)
        cache_allowed = request.allow_shared_cache and request.privacy_mode == PrivacyMode.SHARED_COURSE
        cache_key = request.cache_key(source_fingerprints)
        if cache_allowed:
            cached = self.cache.get(cache_key)
            if cached:
                return replace(cached, cache_hit=True, credits_charged=0)

        decisions = rank_models(request, self.models.list_profiles())
        output_budget = max_output_tokens(request)
        last_error: Exception | None = None
        successful = None
        rejected_grounding = None

        for attempt_index, decision in enumerate(decisions, start=1):
            provider = self.providers.get((decision.profile.provider, decision.profile.model))
            if provider is None:
                last_error = ValueError("selected_ai_provider_unavailable")
                continue

            effective_context_tokens = context_tokens_for(
                request.max_context_tokens, decision.profile.max_context_tokens, output_budget)
            attempt_context, attempt_selected = build_context(chunks, max_tokens=effective_context_tokens, query=question)
            attempt_confidence = evidence_confidence(attempt_selected)
            attempt_safety_flags = safety_flags

            budget_reservation = None
            if self.global_budget is not None:
                budget_reservation = self.global_budget.reserve(decision.credits)
            try:
                reservation = self.credits.reserve(account_id=request.account_id, credits=decision.credits)
            except Exception:
                if budget_reservation is not None:
                    self.global_budget.release(budget_reservation)
                raise

            try:
                result = provider.generate(
                    system_prompt=SYSTEM_PROMPT,
                    user_prompt=user_prompt(request, attempt_context),
                    max_output_tokens=output_budget,
                )
                answer_text = result.usable_text()

                numeric_flags = unsupported_numeric_claims(answer_text, question, attempt_selected) if request.requires_sources else ()
                coverage = grounding_coverage(answer_text, question, attempt_selected) if request.requires_sources else 1.0
                if numeric_flags:
                    attempt_safety_flags = tuple((*attempt_safety_flags, "unsupported_numeric_claim:" + ",".join(numeric_flags)))
                    attempt_confidence = confidence_with_unsupported_numbers(attempt_confidence)
                if request.requires_sources and is_weakly_grounded(coverage):
                    attempt_safety_flags = tuple((*attempt_safety_flags, f"low_grounding_coverage:{coverage:.3f}"))
                    attempt_confidence = confidence_when_weakly_grounded(attempt_confidence, coverage)

                # Premium behavior: reject a badly grounded answer and refund the
                # student's credits. Vendor spend is still counted globally because
                # the external call actually happened.
                if request.requires_sources and is_grounding_rejected(coverage):
                    self.credits.release(reservation.id)
                    if budget_reservation is not None:
                        # Vendor spend happened even though the user is not charged.
                        self.global_budget.commit(budget_reservation)
                    rejected_grounding = (
                        decision, result, attempt_selected, attempt_confidence,
                        attempt_safety_flags, attempt_index, coverage,
                    )
                    last_error = RuntimeError("low_grounding_response")
                    continue

                self.credits.commit(reservation.id)
                if budget_reservation is not None:
                    self.global_budget.commit(budget_reservation)
                successful = (
                    decision,
                    result,
                    answer_text,
                    attempt_selected,
                    attempt_confidence,
                    attempt_safety_flags,
                    attempt_index,
                    coverage,
                )
                break
            except Exception as exc:
                last_error = exc
                try:
                    self.credits.release(reservation.id)
                finally:
                    if budget_reservation is not None:
                        self.global_budget.release(budget_reservation)
                continue

        if successful is None:
            if rejected_grounding is not None:
                decision, result, selected, confidence, safety_flags, attempt_index, coverage = rejected_grounding
                return AssistantAnswer(
                    text="La réponse générée n’est pas suffisamment soutenue par les passages du cours. EduNova préfère l’écarter plutôt que te présenter une explication potentiellement inventée. Aucun crédit IA n’a été consommé.",
                    citations=citations_for(selected), grounded=False, confidence=confidence, abstained=True,
                    provider=decision.profile.provider, model=decision.profile.model, credits_charged=0, cache_hit=False,
                    safety_flags=safety_flags, usage={"input_tokens": result.input_tokens, "output_tokens": result.output_tokens},
                    route_reason=f"post_generation_grounding_reject;attempt={attempt_index}", grounding_coverage=coverage,
                    source_count=len(selected), prompt_version=PROMPT_VERSION,
                )
            if isinstance(last_error, ValueError) and str(last_error) == "selected_ai_provider_unavailable":
                raise last_error
            if last_error is not None:
                raise last_error
            raise ValueError("selected_ai_provider_unavailable")

        decision, result, answer_text, selected, confidence, safety_flags, attempt_index, coverage = successful

        answer = AssistantAnswer(
            text=answer_text,
            citations=citations_for(selected),
            grounded=bool(selected) or request.privacy_mode == PrivacyMode.NO_DOCUMENT,
            confidence=reported_confidence(confidence, request.privacy_mode),
            abstained=False,
            provider=decision.profile.provider,
            model=decision.profile.model,
            credits_charged=decision.credits,
            cache_hit=False,
            safety_flags=safety_flags,
            usage={"input_tokens": result.input_tokens, "output_tokens": result.output_tokens},
            route_reason=f"{decision.reason};attempt={attempt_index}",
            grounding_coverage=coverage,
            source_count=len(selected),
            prompt_version=PROMPT_VERSION,
        )
        if cache_allowed:
            self.cache.set(cache_key, answer, ttl_seconds=ANSWER_CACHE_TTL_SECONDS)
        return answer
    _retrieval_queries = staticmethod(retrieval_queries)
    def _resolve_context(self, request: AssistantRequest) -> tuple[SourceChunk, ...]:
        if request.privacy_mode == PrivacyMode.PERSONAL_DOCUMENT:
            request.ensure_personal_analysis_allowed(self.allow_personal_remote)
            # Context is supplied ephemerally by the client and is never persisted by this service.
            return tuple(request.local_context[:MAX_LOCAL_CHUNKS])
        if request.privacy_mode == PrivacyMode.SHARED_COURSE:
            request.ensure_course_selected()
            return best_passages(
                chunk
                for query in retrieval_queries(request.question, request.task)
                for chunk in self.retriever.search(course_id=request.course_id, query=query, limit=RESULTS_PER_QUERY))
        return ()
