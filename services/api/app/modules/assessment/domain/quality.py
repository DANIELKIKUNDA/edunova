"""Editorial quality of a question: score, gates, Bloom inference and difficulty."""
from app.modules.assessment.domain.model import BloomLevel, QuestionQualityReport, QuestionType

PERFECT_SCORE = 100
MIN_STEM_CHARS = 20
MIN_HIGHER_ORDER_STEM_CHARS = 80
MIN_VIGNETTE_CHARS = 120
MIN_EXPLANATION_CHARS = 20
SUBSTANTIVE_FEEDBACK_CHARS = 80
MIN_REASONING_STEPS = 2
MIN_OPTIONS = 3
HIGHER_ORDER_LEVELS = frozenset({BloomLevel.APPLY, BloomLevel.ANALYZE, BloomLevel.EVALUATE, BloomLevel.CREATE})
VERB_MATCH_CONFIDENCE = 85
DEFAULT_CONFIDENCE = 55
MIN_DIFFICULTY = 1
MAX_DIFFICULTY = 5


def clamp_difficulty(value: int) -> int:
    return max(MIN_DIFFICULTY, min(MAX_DIFFICULTY, value))


def imported_difficulty(bloom: BloomLevel) -> int:
    """Without any other clue, difficulty climbs one step every two Bloom levels."""
    return clamp_difficulty(1 + list(BloomLevel).index(bloom) // 2)


def assess_question_quality(kind,prompt,choices,correct,explanation,pages,bloom_level,learning_objective,cognitive_steps=(),distractor_rationales=(),clinical_vignette=False):
 kind=QuestionType(kind); bloom=BloomLevel(bloom_level); blocking=[]; warnings=[]; strengths=[]; score=PERFECT_SCORE
 text=prompt.strip()
 if len(text)<MIN_STEM_CHARS:blocking.append('stem_too_short');score-=25
 if not learning_objective.strip():blocking.append('learning_objective_missing');score-=20
 if not pages:blocking.append('source_pages_missing');score-=15
 if len(explanation.strip())<MIN_EXPLANATION_CHARS:warnings.append('explanation_too_shallow');score-=10
 higher=bloom in HIGHER_ORDER_LEVELS
 if higher and len(cognitive_steps)<MIN_REASONING_STEPS:warnings.append('higher_order_reasoning_steps_missing');score-=15
 if bloom==BloomLevel.CREATE and kind not in {QuestionType.SHORT,QuestionType.EXERCISE}:blocking.append('create_level_requires_constructed_response');score-=30
 if higher and len(text)<MIN_HIGHER_ORDER_STEM_CHARS:warnings.append('higher_order_stem_lacks_context');score-=10
 if clinical_vignette and len(text)<MIN_VIGNETTE_CHARS:warnings.append('clinical_vignette_too_thin');score-=10
 if kind in {QuestionType.SINGLE,QuestionType.MULTIPLE}:
  if len(choices)<MIN_OPTIONS:warnings.append('too_few_options');score-=10
  if len(set(x.strip().casefold() for x in choices))!=len(choices):blocking.append('duplicate_options');score-=20
  if higher and not distractor_rationales:warnings.append('higher_order_distractor_rationales_missing');score-=10
  if distractor_rationales and len(distractor_rationales)!=len(choices):warnings.append('distractor_rationale_coverage');score-=5
  if any(x.strip().casefold() in {'toutes les réponses','aucune réponse','all of the above','none of the above'} for x in choices):warnings.append('meta_option_discouraged');score-=5
 low=text.casefold()
 if any(x in low for x in ('toujours','jamais','évidemment')):warnings.append('absolute_cue_language');score-=5
 if higher:strengths.append('higher_order_cognition')
 if clinical_vignette:strengths.append('authentic_context')
 if len(explanation.strip())>=SUBSTANTIVE_FEEDBACK_CHARS:strengths.append('substantive_feedback')
 if pages:strengths.append('source_grounded')
 return QuestionQualityReport(max(0,min(PERFECT_SCORE,score)),bloom.value,higher,tuple(blocking),tuple(warnings),tuple(strengths))


def infer_bloom_level(prompt):
 t=prompt.casefold()
 rules=((BloomLevel.CREATE,('concevoir','élaborer','construire','proposer un plan','design','create')),(BloomLevel.EVALUATE,('évaluer','justifier','critiquer','défendre','evaluate','justify')),(BloomLevel.ANALYZE,('analyser','comparer','différencier','interpréter','analyze','compare')),(BloomLevel.APPLY,('appliquer','calculer','résoudre','déterminer','prédire','apply','calculate')),(BloomLevel.UNDERSTAND,('expliquer','résumer','classer','illustrer','explain','summarize')))
 for level,verbs in rules:
  if any(v in t for v in verbs):return level,VERB_MATCH_CONFIDENCE
 return BloomLevel.REMEMBER,DEFAULT_CONFIDENCE
