"""What authored study material must satisfy before it is kept: written by a model, accepted by rules."""
from __future__ import annotations

import re

from .quality import normalized_text

SECTION_CHARS = 6000
MAX_SECTIONS = 200
CHOICE_LETTERS = ('A', 'B', 'C', 'D', 'E')
MIN_QUOTE_CHARS = 20
EXPRESS_POINTS = 8
AUTHORED_CONFIDENCE = .90
OPEN_FORMATS = ('ouverte', 'definition', 'situation')
MIN_POINTS = 1
MAX_POINTS = 20
_NUMBER = re.compile(r'(?<!\w)\d+(?:[.,]\d+)?')


def split_sections(pages):
    """Consecutive pages grouped up to a size budget; an oversized page is cut, never dropped."""
    sections, current, size = [], [], 0
    for page in pages:
        for start in range(0, len(page['text']), SECTION_CHARS):
            piece = {'number': page['number'], 'text': page['text'][start:start + SECTION_CHARS]}
            if current and size + len(piece['text']) > SECTION_CHARS:
                sections.append(current)
                current, size = [], 0
            current.append(piece)
            size += len(piece['text'])
    if current:
        sections.append(current)
    if len(sections) > MAX_SECTIONS:
        raise ValueError('factory_source_too_large')
    return sections


def numbers_of(text):
    return set(_NUMBER.findall(text))


def cited_page(section, quote):
    """The page of the section that really contains the quote, or nothing."""
    if not isinstance(quote, str):
        return None
    wanted = normalized_text(quote)
    if len(wanted) < MIN_QUOTE_CHARS:
        return None
    return next((p['number'] for p in section if wanted in normalized_text(p['text'])), None)


def _clean(value):
    return ' '.join(value.split()) if isinstance(value, str) else ''


def grounded_statement(section, item, fields):
    """The named texts, their exact quote and its page; nothing when a claim is not backed."""
    if not isinstance(item, dict):
        return None
    texts = {name: _clean(item.get(name)) for name in fields}
    quote = item.get('quote')
    page = cited_page(section, quote)
    if page is None or not all(texts.values()):
        return None
    if numbers_of(' '.join(texts.values())) - numbers_of(quote):
        return None
    return {**texts, 'quote': quote, 'page': page}


def grounded_question(section, item):
    """A question with five different choices, one marked correct, explained from the course."""
    base = grounded_statement(section, item, ('question', 'explanation'))
    if base is None:
        return None
    raw = item.get('choices')
    choices = [_clean(c) for c in raw] if isinstance(raw, list) else []
    correct = _clean(item.get('correct')).upper()
    if len(choices) != len(CHOICE_LETTERS) or not all(choices) or correct not in CHOICE_LETTERS:
        return None
    if len({normalized_text(c) for c in choices}) != len(choices):
        return None
    answer = choices[CHOICE_LETTERS.index(correct)]
    if numbers_of(answer) - numbers_of(base['quote']):
        return None
    return {**base, 'choices': choices, 'correct': correct, 'answer': answer}


def grounded_exercise(section, item):
    """A written question as teachers set it: the expected answer and its marks."""
    base = grounded_statement(section, item, ('question', 'answer'))
    if base is None:
        return None
    form, points = _clean(item.get('format')).lower(), item.get('points')
    if form not in OPEN_FORMATS or type(points) is not int or not MIN_POINTS <= points <= MAX_POINTS:
        return None
    return {**base, 'format': form, 'points': points}


def tied_note(section, item):
    """An addition to the course: free in what it says, tied to the passage it completes or corrects."""
    if not isinstance(item, dict):
        return None
    title, text, page = _clean(item.get('title')), _clean(item.get('text')), cited_page(section, item.get('quote'))
    return {'title': title, 'text': text, 'quote': item['quote'], 'page': page} if title and text and page else None


def prepared_material(pages, material):
    """Material prepared outside the application, held to the same rules as a model's.

    All of it is accepted or none: whoever prepared it must know what to correct.
    """
    rules = {
        'points': lambda item: grounded_statement(pages, item, ('text',)),
        'flashcards': lambda item: grounded_statement(pages, item, ('front', 'back')),
        'questions': lambda item: grounded_question(pages, item),
        'exercises': lambda item: grounded_exercise(pages, item),
        'complements': lambda item: tied_note(pages, item),
    }
    kept, refused = {}, []
    for family, rule in rules.items():
        items = material.get(family) or []
        kept[family] = [rule(item) for item in items]
        refused += [f'{family} {n}' for n, item in enumerate(kept[family], start=1) if item is None]
    if refused:
        raise ValueError('prepared_material_refused: ' + ', '.join(refused))
    if not any(kept.values()):
        raise ValueError('prepared_material_empty')
    return kept


def supported_exercises(exercises, verdicts):
    """Only the exercises a second reading finds entirely backed by the excerpt."""
    return [e for n, e in enumerate(exercises, start=1) if verdicts.get(str(n)) is True]


def confirmed_questions(questions, verdicts):
    """Only the questions a second, blind reading answers with the same single letter."""
    kept = []
    for position, question in enumerate(questions, start=1):
        verdict = verdicts.get(str(position))
        if isinstance(verdict, list) and [str(v).strip().upper() for v in verdict] == [question['correct']]:
            kept.append(question)
    return kept
