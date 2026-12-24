"""Limits on what may be asked of a generator and how much source it may read."""
from app.shared.domain.errors import ValidationError

MIN_GENERATED_ITEMS = 3
MAX_GENERATED_ITEMS = 50
DEFAULT_FLASHCARD_COUNT = 12
DEFAULT_QUIZ_COUNT = 10
DEFAULT_DIFFICULTY = 3
DEFAULT_SUMMARY_MINUTES = 5
SINGLE_CHOICE_OPTION_COUNT = 4

DEFAULT_CONTEXT_TOKEN_BUDGET = 6000
MIN_CONTEXT_TOKEN_BUDGET = 500
CHARS_PER_TOKEN_ESTIMATE = 4
SOURCE_EXCERPT_CHARS = 280


def ensure_item_count(label: str, count: int) -> None:
    if not MIN_GENERATED_ITEMS <= count <= MAX_GENERATED_ITEMS:
        raise ValidationError(f"{label} count must be between {MIN_GENERATED_ITEMS} and {MAX_GENERATED_ITEMS}")


def option_id(index: int) -> str:
    """Options are lettered A, B, C... in the order they are proposed."""
    return chr(ord("A") + index)


def ensure_single_choice_options(options) -> None:
    if len(options) != SINGLE_CHOICE_OPTION_COUNT:
        raise ValidationError(f"generated single-choice question must have exactly {SINGLE_CHOICE_OPTION_COUNT} options")


def ensure_single_choice_answer(correct_index: int) -> None:
    if correct_index not in range(SINGLE_CHOICE_OPTION_COUNT):
        raise ValidationError(f"generated correct_index must be between 0 and {SINGLE_CHOICE_OPTION_COUNT - 1}")


def ensure_context_budget(max_token_estimate: int) -> None:
    if max_token_estimate < MIN_CONTEXT_TOKEN_BUDGET:
        raise ValidationError(f"max_token_estimate must be >= {MIN_CONTEXT_TOKEN_BUDGET}")


def clipped_char_budget(max_token_estimate: int) -> int:
    return max_token_estimate * CHARS_PER_TOKEN_ESTIMATE
