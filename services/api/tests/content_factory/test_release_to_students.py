from datetime import UTC, datetime

import pytest

from app.modules.editorial.domain.model import EditorialMember, EditorialRole
from app.modules.library.domain.model import LibraryCourse, PublicationState
from app.modules.library.domain.study_pack import build_study_pack
from app.runtime import runtime
from test_content_factory import account, client, processed


def _ready_run(headers):
    document = processed(headers)
    run = client.post('/v1/content-factory/runs', headers=headers,
                      json={'document_id': document, 'requested_assets': ['summary_express', 'quiz', 'flashcard']}).json()
    assert client.post(f"/v1/content-factory/runs/{run['id']}/process", headers=headers).json()['state'] == 'ready_for_review'
    return runtime.content_factory_queries.run(run['id'])


def _publish_course(item_id):
    runtime.library_repository.save_course(LibraryCourse(
        id=f'editorial-{item_id}', faculty_domain='Médecine', program='Médecine humaine', level='BAC 1', semester='',
        title='Cellule', slug=f'cellule-{item_id}', description='', publication_state=PublicationState.PUBLISHED,
        premium_required=True, active_version_id='v1', updated_at=datetime.now(UTC)))


def test_students_receive_the_material_only_after_the_team_publishes_it():
    _, team = account()
    run = _ready_run(team)
    release = f'/v1/content-factory/runs/{run.id}/release'
    assert client.post(release, headers=team).json()['detail'] == 'study_pack_course_not_published'

    _publish_course(run.editorial_item_id)
    student_id, student = account()
    runtime.editorial_repository.save_member(EditorialMember(student_id, EditorialRole.EDITOR, False))
    pack_url = f'/v1/library/courses/editorial-{run.editorial_item_id}/study-pack'
    assert client.get(pack_url, headers=student).status_code == 404
    assert client.post(release, headers=student).status_code == 403

    out = client.post(release, headers=team)
    assert out.status_code == 200, out.text
    pack = client.get(pack_url, headers=student).json()
    assert pack['summaries'][0]['body']
    # Drafts made without a writer quote nothing: no card or question reaches a student.
    assert pack['flashcards'] == [] and pack['questions'] == []
    assert client.get(pack_url).status_code == 401


def test_catalog_matches_a_promotion_typed_differently():
    _publish_course('typed-labels')
    found = client.get('/v1/library/catalog', params={
        'faculty_domain': 'medecine', 'program': 'MEDECINE HUMAINE', 'level': 'bac1', 'semester': 'S1'}).json()
    assert 'editorial-typed-labels' in {course['id'] for course in found['courses']}


def test_written_material_becomes_cards_questions_and_exercises():
    quote = 'La membrane contrôle les échanges.'
    pack = build_study_pack([
        ('s', 'summary_detailed', 'Résumé', {'points': [{'text': 'La membrane filtre.'}]}),
        ('f', 'flashcard', 'Carte', {'front': 'Rôle ?', 'back': 'Filtrer.', 'quote': quote, 'page': 2}),
        ('q', 'quiz', 'Question', {'question': 'Qui filtre ?', 'choices': ['a', 'b', 'c', 'd', 'e'], 'correct': 'C',
                                   'explanation': 'Voir p. 2.', 'quote': quote, 'page': 2}),
        ('e', 'exercise', 'Exercice', {'question': 'Expliquez.', 'answer': 'Elle filtre.', 'points': 4, 'quote': quote}),
        ('r', 'rag_chunk', 'Segment', {'text': quote}),
    ])
    assert pack['summaries'][0]['body'] == '• La membrane filtre.'
    assert pack['questions'][0]['correct_index'] == 2
    assert pack['exercises'][0]['points'] == 4 and pack['flashcards'][0]['page'] == 2
    with pytest.raises(ValueError):
        build_study_pack([])
