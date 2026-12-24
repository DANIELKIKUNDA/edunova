"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class QuestionView:
    id: Any
    bank_id: Any
    course_id: Any
    chapter_id: Any
    kind: Any
    prompt: Any
    choices: Any
    correct: Any
    explanation: Any
    source_pages: Any
    provenance_sha256: Any
    difficulty: Any
    approved: Any
    points: Any
    bloom_level: Any
    learning_objective: Any
    cognitive_steps: Any
    distractor_rationales: Any
    quality_score: Any
    clinical_vignette: Any


@dataclass(frozen=True)
class BlueprintView:
    id: Any
    title: Any
    course_id: Any
    duration_minutes: Any
    question_count: Any
    pass_percent: Any
    shuffle: Any
    approved_only: Any
    row_version: Any
    bloom_distribution: Any
    min_quality_score: Any


@dataclass(frozen=True)
class AttemptView:
    id: Any
    account_id: Any
    blueprint_id: Any
    question_ids: Any
    started_at: Any
    expires_at: Any
    state: Any
    answers: Any
    submitted_at: Any
    row_version: Any


@dataclass(frozen=True)
class ResultView:
    attempt_id: Any
    earned: Any
    possible: Any
    percent: Any
    passed: Any
    grading_contract_version: Any
    grading_snapshot: Any
    grading_snapshot_sha256: Any
    by_chapter: Any
    by_bloom: Any
    questions: Any
