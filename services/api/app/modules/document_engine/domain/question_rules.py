"""What counts as an exam question in extracted text, and how sure we are."""
from __future__ import annotations

import re

MIN_QUESTION_CHARS = 8
# An Arabic number is a more reliable marker than a Roman one.
ARABIC_NUMBER_CONFIDENCE = 0.94
ROMAN_NUMBER_CONFIDENCE = 0.88
QUESTION_MARK_BONUS = 0.03
MAX_CONFIDENCE = 0.99
# A very long "question" has probably swallowed other text.
LONG_QUESTION_CHARS = 700
LONG_QUESTION_PENALTY = 0.12
# A heading is a short line, mostly in capitals.
HEADING_MAX_CHARS = 120
HEADING_MAX_WORDS = 10
HEADING_UPPER_RATIO = 0.80


def is_substantial_question(text: str) -> bool:
    return not len(text) < MIN_QUESTION_CHARS


def question_confidence(number: str, text: str) -> float:
    confidence = ARABIC_NUMBER_CONFIDENCE if re.fullmatch(r"\d{1,3}", number) else ROMAN_NUMBER_CONFIDENCE
    if text.endswith('?'):
        confidence = min(MAX_CONFIDENCE, confidence + QUESTION_MARK_BONUS)
    if len(text) > LONG_QUESTION_CHARS:
        confidence -= LONG_QUESTION_PENALTY
    return round(max(0.0, confidence), 2)


def looks_like_heading(line: str) -> bool:
    letters = [c for c in line if c.isalpha()]
    if not letters or len(line) > HEADING_MAX_CHARS:
        return False
    upper_ratio = sum(c.isupper() for c in letters) / len(letters)
    return upper_ratio > HEADING_UPPER_RATIO and len(line.split()) <= HEADING_MAX_WORDS
