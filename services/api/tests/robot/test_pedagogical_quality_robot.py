"""Offline, synthetic quality robot for the university pilot.

A scripted writer is a test double, not a quality benchmark of an actual AI.
The independently specified gold answers are limited to these five courses.
A passing run is not sufficient to approve real pedagogical material.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
import io
import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from app.main import app
from app.modules.content_factory.application.authoring import CHECK_PROMPT, SUPPORT_PROMPT, WRITE_PROMPT
from app.modules.content_factory.application.ports import Written
from app.modules.content_factory.domain.authoring import grounded_statement
from app.modules.editorial.domain.model import EditorialMember, EditorialRole
from app.modules.identity.application.inputs import RegisterInput
from app.modules.library.domain.model import LibraryCourse, PublicationState
from app.modules.library.domain.study_pack import build_study_pack
from app.runtime import runtime


@dataclass(frozen=True)
class Course:
    name: str
    faculty: str
    quote: str
    point: str
    question: str
    choices: tuple[str, ...]
    correct: str
    explanation: str
    exercise_question: str
    exercise_answer: str
    # These gold values are specified outside the generated JSON and never sent to the
    # authoring prompt. The known fixture cases permit independent assertions only.
    gold_choice: str
    gold_exercise: str
    false_exercise: str
    unsupported_number: str
    false_claim: str


COURSES = (
    Course(
        'java', 'Informatique',
        'int x = 5; int y = x; y = 10; x reste 5.',
        'Une affectation primitive copie la valeur; x reste 5.',
        'Que vaut x apres la derniere affectation ?',
        ('10', '5', '0', 'null', 'indefini'), 'B',
        'La valeur initiale 5 est copiee, puis seule y change.',
        'Donnez la valeur finale de x et de y.',
        'x = 5; y = 10.',
        '5', 'x = 5; y = 10.', 'x = 10; y = 5.', '99',
        'Une affectation primitive partage le meme objet.',
    ),
    Course(
        'java-reference', 'Informatique',
        'Lire un String local non initialise provoque une erreur de compilation en Java.',
        'Lire une variable String locale non initialisee provoque une erreur de compilation.',
        'Que se passe-t-il si on lit un String local non initialise ?',
        ('null', 'Une erreur de compilation', 'Une chaine vide', 'Une exception au demarrage', 'Rien'), 'B',
        'Une variable locale doit etre initialisee avant lecture.',
        'Que donne la lecture d une variable String locale non initialisee ?',
        'Une erreur de compilation.',
        'Une erreur de compilation', 'Une erreur de compilation.', 'null.', '99',
        'Un String local non initialise contient automatiquement null.',
    ),
    Course(
        'maths', 'Sciences',
        'Un rectangle de longueur 8 m et de largeur 3 m a une aire de 24 m2.',
        'L aire du rectangle est de 24 m2.',
        'Quelle est l aire du rectangle ?',
        ('8 m2', '3 m2', '24 m2', '12 m2', '1 m2'), 'C',
        'Le produit de 8 m et de 3 m donne 24 m2.',
        'Calculez l aire du rectangle.',
        '24 m2.',
        '24 m2', '24 m2.', '8 m2.', '99',
        'L aire du rectangle est egale a son perimetre.',
    ),
    Course(
        'physique', 'Sciences',
        'Un mobile a une vitesse constante de 6 m/s pendant 5 s; il parcourt 30 m.',
        'La distance parcourue est de 30 m.',
        'Quelle distance est parcourue ?',
        ('5 m', '6 m', '11 m', '30 m', '12 m'), 'D',
        'La distance est le produit de la vitesse 6 m/s et du temps 5 s.',
        'Donnez la distance parcourue.',
        '30 m.',
        '30 m', '30 m.', '6 m.', '99',
        'La vitesse augmente pendant cet intervalle.',
    ),
    Course(
        'biologie', 'Medecine',
        'La membrane cellulaire controle les echanges entre la cellule et son milieu.',
        'La membrane cellulaire controle les echanges.',
        'Quelle structure controle les echanges de la cellule ?',
        ('Le noyau', 'Le ribosome', 'Le chromosome', 'Le cytosquelette', 'La membrane cellulaire'), 'E',
        'La membrane controle les echanges entre la cellule et son milieu.',
        'Expliquez le role de la membrane cellulaire.',
        'Elle controle les echanges entre la cellule et son milieu.',
        'La membrane cellulaire', 'Elle controle les echanges entre la cellule et son milieu.',
        'Elle stocke les chromosomes.', '99',
        'La membrane cellulaire fabrique les chromosomes.',
    ),
)
# This fixture is a test, not clinical advice or a real course archive.
FAMILIES = ['summary_express', 'summary_detailed', 'flashcard', 'quiz', 'exercise']
ABSENT_QUOTE = 'Ce passage est totalement absent de la source originale.'


def material(course):
    return {
        'points': [{'text': course.point, 'quote': course.quote, 'express': True}],
        'flashcards': [{'front': course.exercise_question, 'back': course.exercise_answer, 'quote': course.quote}],
        'questions': [{'question': course.question, 'choices': list(course.choices), 'correct': course.correct,
                       'explanation': course.explanation, 'quote': course.quote}],
        'exercises': [{'question': course.exercise_question, 'answer': course.exercise_answer,
                       'format': 'ouverte', 'points': 5, 'quote': course.quote}],
    }


def known_answers(course, pack):
    """An independent, deliberately tiny assertion oracle for these exact fixtures."""
    if len(pack['questions']) != 1 or len(pack['exercises']) != 1 or len(pack['flashcards']) != 1:
        return False
    quiz = pack['questions'][0]
    return (
        quiz['choices'][quiz['correct_index']] == course.gold_choice
        and bool(quiz['explanation'])
        and pack['exercises'][0]['answer'] == course.gold_exercise
        and pack['flashcards'][0]['back'] == course.gold_exercise
    )


def create_account(role=EditorialRole.OWNER, active=True):
    account, tokens = runtime.identity_commands.register(RegisterInput(
        display_name='Synthetic robot participant', password='RobotSynthetic!123',
        email=f'pedagogy-{uuid4().hex}@example.com', phone_number=None, device_name='robot'))
    runtime.editorial_repository.save_member(EditorialMember(account.id, role, active))
    return {'Authorization': f'Bearer {tokens.access_token}'}


@pytest.fixture
def api():
    return TestClient(app)


def enqueue(api, headers, course, *, priority=50):
    batch = api.post('/v1/ingestion/batches', headers=headers, json={
        'name': f'Robot {course.name}', 'defaults': {
            'content_kind': 'course', 'faculty_domain': course.faculty, 'program': course.faculty,
            'level': 'BAC1', 'semester': 'S1', 'risk': 'medical' if course.name == 'biologie' else 'standard',
            'rights_status': 'authorized', 'rights_note': 'Original synthetic fixture, no external materials',
        },
    })
    assert batch.status_code == 200, batch.text
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(40, 760, course.quote)
    pdf.drawString(40, 730, 'Extrait original cree uniquement pour le robot de validation.')
    pdf.showPage()
    pdf.save()
    batch_url = f"/v1/ingestion/batches/{batch.json()['id']}"
    document = api.post(f'{batch_url}/files', headers={**headers, 'Idempotency-Key': uuid4().hex},
                        files={'file': (course.name + '.pdf', buffer.getvalue(), 'application/pdf')})
    assert document.status_code == 200, document.text
    started = api.post(f'{batch_url}/start', headers=headers, json={'priority': priority})
    assert started.status_code == 200, started.text
    return batch.json()['id'], document.json()['id']


def ingest(api, headers, course):
    batch_id, document_id = enqueue(api, headers, course)
    worker = f'robot-{uuid4()}'
    # Tests share a database per process. The production global queue could
    # select another test's job (including deliberately incomplete fixtures).
    # Set up the lease for our exact newly queued document, using the same
    # domain transition, then exercise the real processing entry point.
    commands = runtime.ingestion_commands
    repo = runtime.ingestion_repository
    jobs = [job for job in repo.list_jobs(batch_id) if job.document_id == document_id]
    assert len(jobs) == 1 and jobs[0].is_waiting
    job = jobs[0].claimed(worker, commands.now(), commands.lease_seconds)
    repo.save_job(job)
    result = commands.process_job(worker_id=worker, job_id=job.id)
    assert result.document_id == document_id
    return document_id


def send_material(api, headers, document, payload):
    return api.post('/v1/content-factory/prepared', headers=headers, json={'document_id': document, **payload})


def study_pack_after_governed_release(api, team, run, course, *, medical_draft_only=False):
    run_id = run['id']
    assert run['state'] == 'ready_for_review', run
    review = api.get(f'/v1/content-factory/runs/{run_id}/review-package', headers=team)
    assert review.status_code == 200, review.text
    package = review.json()
    assert package['publication_allowed'] is False
    assert package['required_next_state'] == 'human_review'
    assert package['items']
    for item in package['items']:
        evidence = item['evidence']
        assert evidence['page_start'] == 1
        assert sha256(evidence['quote'].encode()).hexdigest() == evidence['quote_sha256']
        assert evidence['quote'] == course.quote
    assert all(gate['passed'] for gate in package['quality_gates'] if gate['severity'] == 'blocking')
    release = f'/v1/content-factory/runs/{run_id}/release'
    assert api.post(release, headers=team).status_code == 422

    # Fixture setup stands in for the separately tested editorial publication pipeline.
    course_id = f"editorial-{run['editorial_item_id']}"
    runtime.library_repository.save_course(LibraryCourse(
        id=course_id, faculty_domain=course.faculty, program=course.faculty, level='BAC1', semester='S1',
        title=f'Robot {course.name}', slug=f'robot-{run_id}', description='', publication_state=PublicationState.PUBLISHED,
        premium_required=True, active_version_id='v1', updated_at=datetime.now(UTC)))
    student = create_account(EditorialRole.EDITOR, active=False)
    pack_url = f'/v1/library/courses/{course_id}/study-pack'
    assert api.get(pack_url, headers=student).status_code == 404
    assert api.post(release, headers=student).status_code == 403
    released = api.post(release, headers=team)
    if medical_draft_only:
        # Authored medical runs are draft-only even after the underlying course
        # is published. Compare expected answers locally, never on a student shelf.
        assert released.status_code == 422, released.text
        assert released.json()['detail'] == 'factory_ai_medical_draft_only'
        assert api.get(pack_url, headers=student).status_code == 404
        assets = [item['asset'] for item in package['items']]
        return build_study_pack(
            (asset['id'], asset['kind'], asset['title'], json.loads(asset['payload_json']))
            for asset in assets)
    assert released.status_code == 200, released.text
    response = api.get(pack_url, headers=student)
    assert response.status_code == 200, response.text
    assert api.get(pack_url).status_code == 401
    return response.json()


def test_robot_does_not_claim_unrelated_high_priority_job(api):
    """An earlier test or queued batch must never be processed by this fixture."""
    team = create_account()
    unrelated_batch, unrelated_doc = enqueue(api, team, COURSES[0], priority=100)
    repo = runtime.ingestion_repository
    original = repo.list_jobs(unrelated_batch)
    assert len(original) == 1 and original[0].is_waiting
    try:
        document = ingest(api, team, COURSES[1])
        assert repo.list_jobs(unrelated_batch) == original
        assert repo.get_result_for_document(unrelated_doc) is None
        assert repo.get_result_for_document(document) is not None
    finally:
        cancelled = api.post(f'/v1/ingestion/batches/{unrelated_batch}/cancel', headers=team)
        assert cancelled.status_code == 200, cancelled.text


@pytest.mark.parametrize('course', COURSES, ids=lambda course: course.name)
def test_robot_prepared_valid_course(api, course):
    team = create_account()
    document = ingest(api, team, course)
    payload = material(course)
    result = send_material(api, team, document, payload)
    assert result.status_code == 200, result.text
    run = result.json()
    assert send_material(api, team, document, payload).json()['id'] == run['id']
    pack = study_pack_after_governed_release(api, team, run, course)
    assert known_answers(course, pack)
    assert len(pack['summaries']) == 2
    assert all(course.point in summary['body'] for summary in pack['summaries'])


@pytest.mark.parametrize('course', COURSES, ids=lambda course: course.name)
def test_robot_prepared_rejects_whole_poisoned_material(api, course):
    team = create_account()
    document = ingest(api, team, course)
    original = material(course)
    poisons = [
        ('points', 'quote', ABSENT_QUOTE),
        ('points', 'text', f'Une valeur sans source est {course.unsupported_number}.'),
        ('flashcards', 'quote', [course.quote]),  # malformed JSON value must not crash
        ('questions', 'choices', ['identique'] * 5),
        ('questions', 'correct', 'Z'),
        ('exercises', 'points', 0),
        ('exercises', 'answer', f'Reponse sans source {course.unsupported_number}.'),
    ]
    before = len(runtime.content_factory_repository.list_runs(500))
    for family, field, bad_value in poisons:
        poisoned = deepcopy(original)
        poisoned[family][0][field] = bad_value
        refused = send_material(api, team, document, poisoned)
        assert refused.status_code == 422, (family, field, refused.text)
        assert family in refused.json()['detail']
    assert len(runtime.content_factory_repository.list_runs(500)) == before


class ScriptedWriter:
    """Inject the output and independent verdicts, keeping all traffic in memory."""
    def __init__(self, course):
        self.course = course
        self.calls = []

    def write(self, *, system_prompt, user_prompt):
        self.calls.append(system_prompt)
        if self.course.quote not in user_prompt:
            raise AssertionError('Source excerpt absent')
        if system_prompt == WRITE_PROMPT:
            draft = material(self.course)
            draft['points'].append({'text': 'Passage invente.', 'quote': ABSENT_QUOTE})
            draft['points'].append({'text': 'Citation malformee.', 'quote': [self.course.quote]})
            draft['points'].append({'text': f'Valeur inventee {self.course.unsupported_number}.', 'quote': self.course.quote})
            original = draft['questions'][0]
            # Valid syntax, wrong letter, and 2 independently marked correct.
            other = 'A' if self.course.correct != 'A' else 'B'
            draft['questions'] += [
                {**original, 'correct': other},
                {**original, 'question': 'Deux bonnes propositions ?', 'correct': self.course.correct},
                {**original, 'choices': ['copie'] * 5},
            ]
            draft['exercises'].append({**draft['exercises'][0], 'answer': self.course.false_exercise})
            return Written(json.dumps(draft), 100, 50)
        if system_prompt == CHECK_PROMPT:
            # The independent fixture key marks the actual correct answer, rejects ambiguity.
            assert self.course.explanation not in user_prompt  # blind read, no solution leakage
            return Written(json.dumps({'1': [self.course.correct], '2': [self.course.correct],
                                       '3': [self.course.correct, 'A']}), 15, 5)
        if system_prompt == SUPPORT_PROMPT:
            return Written(json.dumps({'1': True, '2': False}), 20, 5)
        raise AssertionError('Unexpected prompt')


@pytest.mark.parametrize('course', COURSES, ids=lambda course: course.name)
def test_robot_writer_filters_injected_errors(api, course, monkeypatch):
    team = create_account()
    document = ingest(api, team, course)
    writer = ScriptedWriter(course)
    monkeypatch.setattr(runtime.content_factory_commands, 'writer', writer)
    run = api.post('/v1/content-factory/runs', headers=team, json={
        'document_id': document, 'requested_assets': FAMILIES,
    })
    assert run.status_code == 200, run.text
    process_url = f"/v1/content-factory/runs/{run.json()['id']}/process"
    processed = api.post(process_url, headers=team)
    assert processed.status_code == 200, processed.text
    assert writer.calls == [WRITE_PROMPT, CHECK_PROMPT, SUPPORT_PROMPT]
    again = api.post(process_url, headers=team)
    assert again.status_code == 200
    assert writer.calls == [WRITE_PROMPT, CHECK_PROMPT, SUPPORT_PROMPT]
    pack = study_pack_after_governed_release(
        api, team, processed.json(), course, medical_draft_only=(course.name == 'biologie'))
    assert known_answers(course, pack)
    assert len(pack['summaries']) == 2
    assert all('invente' not in summary['body'] and 'malformee' not in summary['body']
               for summary in pack['summaries'])


@pytest.mark.parametrize('course', COURSES, ids=lambda course: course.name)
def test_robot_discloses_semantic_false_negative_without_releasing_it(api, course):
    """A present citation/number is not a proof of meaning: independent review catches this."""
    team = create_account()
    document = ingest(api, team, course)
    payload = material(course)
    payload['points'][0]['text'] = course.false_claim
    payload['exercises'][0]['answer'] = course.false_exercise
    response = send_material(api, team, document, payload)
    assert response.status_code == 200, response.text
    run = response.json()
    assert run['state'] == 'ready_for_review'
    review = api.get(f"/v1/content-factory/runs/{run['id']}/review-package", headers=team).json()
    assert review['publication_allowed'] is False
    assert review['required_next_state'] == 'human_review'
    assert api.post(f"/v1/content-factory/runs/{run['id']}/release", headers=team).status_code == 422
    exercise = next(x['asset'] for x in review['items'] if x['asset']['kind'] == 'exercise')
    point = next(x['asset'] for x in review['items'] if x['asset']['kind'] == 'summary_detailed')
    # Explicit independent known answers identify the errors; they are never released.
    assert json.loads(exercise['payload_json'])['answer'] != course.gold_exercise
    assert json.loads(point['payload_json'])['points'][0]['text'] != course.point


def test_non_string_quote_is_refused_by_domain_without_crashing():
    course = COURSES[0]
    pages = [{'number': 1, 'text': course.quote}]
    assert grounded_statement(pages, {'text': course.point, 'quote': [course.quote]}, ('text',)) is None
