from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from math import floor
# Margin for slow connections after the official end of an exam.
LATE_ANSWER_TOLERANCE = timedelta(seconds=30)
class QuestionType(StrEnum): SINGLE='single'; MULTIPLE='multiple'; TRUE_FALSE='true_false'; SHORT='short'; EXERCISE='exercise'
class AttemptState(StrEnum): ACTIVE='active'; SUBMITTED='submitted'; GRADED='graded'; ABANDONED='abandoned'
class BloomLevel(StrEnum): REMEMBER='remember'; UNDERSTAND='understand'; APPLY='apply'; ANALYZE='analyze'; EVALUATE='evaluate'; CREATE='create'
@dataclass(frozen=True)
class ExamQuestion:
    id:str; bank_id:str; course_id:str; chapter_id:str|None; kind:QuestionType; prompt:str; choices:tuple[str,...]; correct:tuple[str,...]; explanation:str; source_pages:tuple[int,...]; provenance_sha256:str; difficulty:int=2; approved:bool=True; points:int=1
    bloom_level:BloomLevel=BloomLevel.UNDERSTAND; learning_objective:str=''; cognitive_steps:tuple[str,...]=(); distractor_rationales:tuple[str,...]=(); quality_score:int=0; clinical_vignette:bool=False

    @staticmethod
    def ensure_well_formed(kind, prompt, choices, correct) -> 'QuestionType':
        if not prompt.strip() or not correct:
            raise ValueError('invalid_question')
        kind = QuestionType(kind)
        if kind in {QuestionType.SINGLE, QuestionType.MULTIPLE} and len(choices) < 2:
            raise ValueError('choices_required')
        return kind

    @staticmethod
    def ensure_gift_has_answer(correct) -> None:
        if not correct:
            raise ValueError('gift_answer_missing')

    def mark(self, values) -> int:
        """All-or-nothing: the exact set of expected answers earns the points."""
        return self.points if set(values) == set(self.correct) else 0
@dataclass(frozen=True)
class ExamBlueprint:
    id:str; title:str; course_id:str; duration_minutes:int; question_count:int; pass_percent:int=60; shuffle:bool=True; approved_only:bool=True; row_version:int=1
    bloom_distribution:dict[str,int]|None=None; min_quality_score:int=0

    @staticmethod
    def create(id, title, course_id, duration_minutes, question_count, pass_percent, shuffle,
               bloom_distribution, min_quality_score) -> 'ExamBlueprint':
        if not 5 <= duration_minutes <= 360 or not 1 <= question_count <= 200 or not 0 <= pass_percent <= 100:
            raise ValueError('invalid_blueprint')
        if not 0 <= min_quality_score <= 100:
            raise ValueError('invalid_quality_gate')
        distribution = None
        if bloom_distribution:
            distribution = {BloomLevel(k).value: int(v) for k, v in bloom_distribution.items() if int(v) > 0}
            if sum(distribution.values()) != 100:
                raise ValueError('bloom_distribution_must_equal_100')
        return ExamBlueprint(id, title[:180], course_id, duration_minutes, question_count, pass_percent,
                             shuffle, True, 1, distribution, min_quality_score)

    def select_questions(self, questions) -> list:
        """Apply the approval and quality gates, then the Bloom quotas."""
        eligible = [q for q in questions
                    if (q.approved or not self.approved_only) and q.quality_score >= self.min_quality_score]
        if not self.bloom_distribution:
            return sorted(eligible, key=lambda q: (q.difficulty, q.id))[:self.question_count]
        selected = []
        levels = list(self.bloom_distribution.items())
        quotas = {k: floor(self.question_count * v / 100) for k, v in levels}
        remaining = self.question_count - sum(quotas.values())
        for k, _ in sorted(levels, key=lambda kv: kv[1], reverse=True):
            if remaining <= 0:
                break
            quotas[k] += 1
            remaining -= 1
        for level, n in quotas.items():
            pool = sorted((q for q in eligible if q.bloom_level.value == level),
                          key=lambda q: (-q.quality_score, -q.difficulty, q.id))
            if len(pool) < n:
                raise ValueError(f'insufficient_bloom_questions:{level}:{n}')
            selected.extend(pool[:n])
        return selected

    def ensure_enough_questions(self, questions) -> None:
        if len(questions) < self.question_count:
            raise ValueError('insufficient_approved_questions')
@dataclass(frozen=True)
class AttemptAnswer:
    question_id:str; values:tuple[str,...]; marked_for_review:bool=False
@dataclass(frozen=True)
class ExamAttempt:
    id:str; account_id:str; blueprint_id:str; question_ids:tuple[str,...]; started_at:datetime; expires_at:datetime; state:AttemptState=AttemptState.ACTIVE; answers:tuple[AttemptAnswer,...]=(); submitted_at:datetime|None=None; row_version:int=1

    def ensure_open(self, row_version: int) -> None:
        if self.state != AttemptState.ACTIVE:
            raise ValueError('attempt_closed')
        if self.row_version != row_version:
            raise ValueError('assessment_version_conflict')

    def with_answer(self, question_id, values, marked, row_version, now) -> 'ExamAttempt':
        self.ensure_open(row_version)
        # Some databases return naive timestamps; they are stored in UTC.
        deadline = self.expires_at if self.expires_at.tzinfo else self.expires_at.replace(tzinfo=UTC)
        if now > deadline + LATE_ANSWER_TOLERANCE:
            raise ValueError('attempt_expired')
        if question_id not in self.question_ids:
            raise ValueError('question_not_in_attempt')
        answers = {x.question_id: x for x in self.answers}
        answers[question_id] = AttemptAnswer(question_id, tuple(values), marked)
        ordered = tuple(answers[k] for k in self.question_ids if k in answers)
        return replace(self, answers=ordered, row_version=self.row_version + 1)

    def grade(self, blueprint, questions, now):
        """Return the closed attempt and its result. `questions` maps id to
        question; a missing or foreign question aborts the whole grading."""
        if not blueprint or not self.question_ids or len(self.question_ids) != len(set(self.question_ids)):
            raise ValueError('assessment_invalid_grading_source')
        answers = {x.question_id: x.values for x in self.answers}
        results, earned, possible, chapters, levels = [], 0, 0, {}, {}
        for qid in self.question_ids:
            q = questions.get(qid)
            if not q or q.course_id != blueprint.course_id or type(q.points) is not int or q.points <= 0:
                raise ValueError('assessment_invalid_grading_source')
            points = q.mark(answers.get(qid, ()))
            right = points == q.points
            possible += q.points
            earned += points
            key = q.chapter_id or 'course'
            chapters[key] = chapters.get(key, 0) + (100 if right else 0)
            levels.setdefault(q.bloom_level.value, []).append(100 if right else 0)
            results.append(QuestionResult(q.id, points, q.points, right, q.explanation, q.source_pages,
                                          q.chapter_id, q.bloom_level.value, q.learning_objective))
        by_bloom = {k: round(sum(v) / len(v)) for k, v in levels.items()}
        percent = round(100 * earned / possible) if possible else 0
        result = ExamResult(self.id, earned, possible, percent, percent >= blueprint.pass_percent,
                            chapters, tuple(results), by_bloom)
        closed = replace(self, state=AttemptState.GRADED, submitted_at=now, row_version=self.row_version + 1)
        return closed, result
def _as_utc(moment):
    # Some databases return naive timestamps; they are stored in UTC.
    return moment.astimezone(UTC) if moment.tzinfo else moment.replace(tzinfo=UTC)

def ensure_attempt_finalizable(stored, graded, already_graded):
    """`graded` must be the single next version of the still active `stored` attempt.
    `already_graded` is only asked once everything else holds."""
    if (not stored or stored.state!=AttemptState.ACTIVE or
        stored.account_id!=graded.account_id or
        stored.blueprint_id!=graded.blueprint_id or
        stored.row_version!=graded.row_version-1 or
        stored.question_ids!=list(graded.question_ids) or
        graded.state!=AttemptState.GRADED or
        not graded.submitted_at or
        _as_utc(graded.submitted_at)<_as_utc(stored.started_at) or
        already_graded()):
        raise ValueError('assessment_finalization_conflict')

def ensure_result_recordable(stored, already_graded):
    """A result may only be added to a graded attempt that has none: a grade is never rewritten."""
    if not stored or stored.state!=AttemptState.GRADED or already_graded():
        raise ValueError('assessment_finalization_conflict')
@dataclass(frozen=True)
class QuestionResult:
    question_id:str; earned:int; possible:int; correct:bool; explanation:str; source_pages:tuple[int,...]; chapter_id:str|None; bloom_level:str='understand'; learning_objective:str=''
@dataclass(frozen=True)
class ExamResult:
    attempt_id:str; earned:int; possible:int; percent:int; passed:bool; by_chapter:dict[str,int]; questions:tuple[QuestionResult,...]; by_bloom:dict[str,int]|None=None
@dataclass(frozen=True)
class QuestionQualityReport:
    score:int; bloom_level:str; higher_order:bool; blocking_issues:tuple[str,...]; warnings:tuple[str,...]; strengths:tuple[str,...]

class ImportFormat(StrEnum): GIFT='gift'; MOODLE_XML='moodle_xml'; PLAIN='plain'
class ReviewStatus(StrEnum): IMPORTED='imported'; ANALYZED='analyzed'; NEEDS_REVIEW='needs_review'; APPROVED='approved'; REJECTED='rejected'
@dataclass(frozen=True)
class QuestionOrigin:
    id:str; question_id:str; source_document_id:str; source_format:ImportFormat; external_id:str|None; original_text:str; import_sha256:str; duplicate_fingerprint:str; inferred_bloom:BloomLevel; bloom_confidence:int; review_status:ReviewStatus=ReviewStatus.IMPORTED; recurrent_theme:str|None=None
@dataclass(frozen=True)
class QuestionImportReport:
    source_document_id:str; source_format:str; imported:int; duplicates:int; rejected:int; question_ids:tuple[str,...]; warnings:tuple[str,...]=()
@dataclass(frozen=True)
class VariantSpecification:
    source_question_id:str; target_bloom:str; target_difficulty:int; preserve_learning_objective:str; must_change:tuple[str,...]; must_preserve:tuple[str,...]; forbidden:tuple[str,...]; generation_contract_version:str='question-variant-v1'
