"""A model writes the study material; only what the course backs is kept."""
from __future__ import annotations

import json

from app.modules.content_factory.application.authoring import (
    AuthoredStudyMaterial, CHECK_PROMPT, SUPPORT_PROMPT)
from app.modules.content_factory.application.ports import Written
from app.modules.content_factory.domain.authoring import (
    SECTION_CHARS, confirmed_questions, grounded_exercise, grounded_question, grounded_statement, split_sections)
from app.modules.content_factory.domain.model import FactoryState
from app.runtime import runtime

from test_fixes_D import account, processed_document

QUOTE = 'La membrane cellulaire controle les echanges et maintient homeostasie.'
SECTION = [{'number': 3, 'text': QUOTE}]


def question(**changes):
    return {'question': 'Qui controle les echanges ?', 'choices': ['Le noyau', 'La membrane', 'Le ribosome',
            'La paroi', 'La vacuole'], 'correct': 'B', 'explanation': 'La membrane les controle.',
            'quote': QUOTE, **changes}


def exercise(**changes):
    return {'question': 'Explique le role de la membrane.', 'answer': 'Elle controle les echanges.',
            'format': 'ouverte', 'points': 3, 'quote': QUOTE, **changes}


class Writer:
    def __init__(self, verdict='B'):
        self.verdict = verdict
        self.prompts = []

    def write(self, *, system_prompt, user_prompt):
        self.prompts.append(user_prompt)
        if system_prompt == SUPPORT_PROMPT:
            return Written(json.dumps({'1': self.verdict == 'B'}), 10, 2)
        if system_prompt == CHECK_PROMPT:
            return Written(json.dumps({'1': [self.verdict]}), 10, 2)
        return Written('```json\n' + json.dumps({
            'points': [{'text': 'La membrane regule les echanges.', 'quote': QUOTE},
                       {'text': 'Affirmation inventee.', 'quote': 'Un passage absent du cours fourni.'}],
            'flashcards': [{'front': 'Role de la membrane ?', 'back': 'Controler les echanges.', 'quote': QUOTE}],
            'questions': [question()], 'exercises': [exercise()]}) + '\n```', 100, 50)


def test_only_what_the_course_backs_is_kept():
    assert grounded_statement(SECTION, {'text': 'Vrai.', 'quote': QUOTE}, ('text',))['page'] == 3
    assert grounded_statement(SECTION, {'text': 'Il y en a 12.', 'quote': QUOTE}, ('text',)) is None
    assert grounded_question(SECTION, question())['answer'] == 'La membrane'
    assert grounded_question(SECTION, question(choices=['a', 'b', 'c', 'd'])) is None
    assert grounded_question(SECTION, question(choices=['a', 'a', 'c', 'd', 'e'])) is None
    assert grounded_question(SECTION, question(quote='Un passage absent du cours fourni.')) is None


def test_a_question_needs_the_same_single_answer_from_a_blind_reading():
    kept = [{'correct': 'B'}]
    assert confirmed_questions(kept, {'1': ['b']}) == kept
    for verdicts in ({'1': ['A']}, {'1': ['A', 'B']}, {'1': []}, {}):
        assert confirmed_questions(kept, verdicts) == []


def test_long_courses_are_cut_without_losing_text():
    pages = [{'number': n, 'text': 'x' * (SECTION_CHARS - 1)} for n in (1, 2)] + [{'number': 3, 'text': 'y' * (SECTION_CHARS + 1)}]
    sections = split_sections(pages)
    assert sum(len(p['text']) for s in sections for p in s) == sum(len(p['text']) for p in pages)
    assert all(sum(len(p['text']) for p in s) <= SECTION_CHARS for s in sections)


def test_the_blind_reading_does_not_see_the_answer():
    writer = Writer()
    produced = list(AuthoredStudyMaterial(writer).assets(SECTION, {'quiz'}))
    assert [p[0] for p in produced] == ['quiz']
    assert 'La membrane les controle' not in writer.prompts[1]
    assert list(AuthoredStudyMaterial(Writer('A')).assets(SECTION, {'quiz'})) == []


def test_a_processed_course_becomes_authored_material_ready_for_review(monkeypatch):
    actor, headers = account()
    document = processed_document(headers)
    commands = runtime.content_factory_commands
    monkeypatch.setattr(commands, 'writer', Writer())
    run = commands.create_run(actor, document, ['summary_express', 'summary_detailed', 'flashcard', 'quiz', 'rag_chunk'])
    assert run.pipeline_version == commands.AUTHORED_PIPELINE
    done = commands.process(actor, run.id)
    assert done.state == FactoryState.READY_FOR_REVIEW, done.last_error
    assets = runtime.content_factory_repository.assets(run.id)
    by_kind = {a.kind.value: json.loads(a.payload_json) for a in assets}
    assert by_kind['quiz']['type'] == 'mcq' and len(by_kind['quiz']['choices']) == 5
    assert 'inventee' not in by_kind['summary_detailed']['text']


def test_written_exercises_keep_their_marks_and_need_a_second_reading():
    assert grounded_exercise(SECTION, exercise())['points'] == 3
    for wrong in ({'points': 0}, {'points': '3'}, {'format': 'qcm'}, {'answer': ''}):
        assert grounded_exercise(SECTION, exercise(**wrong)) is None
    kept = list(AuthoredStudyMaterial(Writer()).assets(SECTION, {'exercise'}))
    assert [p[0] for p in kept] == ['exercise']
    assert list(AuthoredStudyMaterial(Writer('A')).assets(SECTION, {'exercise'})) == []
