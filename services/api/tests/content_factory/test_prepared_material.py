"""Course material prepared outside the application enters by the same rules as a model's."""
from app.runtime import runtime
from test_content_factory import account, client, processed
from test_release_to_students import _publish_course

QUOTE = 'La membrane cellulaire controle les echanges'
MATERIAL = {
    'points': [{'text': 'La membrane contrôle les échanges.', 'quote': QUOTE},
               {'text': 'Elle maintient l’homéostasie.', 'quote': 'echanges et maintient homeostasie', 'express': True}],
    'flashcards': [{'front': 'Rôle ?', 'back': 'Contrôler les échanges.', 'quote': QUOTE}],
    'questions': [{'question': 'Qui contrôle les échanges ?', 'choices': ['La membrane', 'Le noyau', 'Le nerf', 'L’os', 'Le sang'],
                   'correct': 'A', 'explanation': 'C’est son rôle.', 'quote': QUOTE}],
    'exercises': [{'question': 'Expliquez.', 'answer': 'Elle contrôle les échanges.', 'format': 'ouverte', 'points': 5, 'quote': QUOTE}],
    'complements': [{'title': 'Épaisseur', 'text': 'Environ 7,5 nanomètres.', 'quote': QUOTE}],
}


def send(headers, document, **changes):
    return client.post('/v1/content-factory/prepared', headers=headers, json={'document_id': document, **MATERIAL, **changes})


def test_prepared_material_reaches_students_with_additions_kept_apart():
    _, team = account()
    document = processed(team)
    run = send(team, document).json()
    assert run['state'] == 'ready_for_review' and run['quality_score'] == 100
    assert send(team, document).json()['id'] == run['id']

    _publish_course(run['editorial_item_id'])
    assert client.post(f"/v1/content-factory/runs/{run['id']}/release", headers=team).status_code == 200
    pack = client.get(f"/v1/library/courses/editorial-{run['editorial_item_id']}/study-pack", headers=team).json()
    bodies = {s['kind']: s['body'] for s in pack['summaries']}
    assert bodies['express'] == '• Elle maintient l’homéostasie.'
    assert bodies['complete'].count('•') == 2
    assert '7,5' in bodies['complement'] and '7,5' not in bodies['complete']
    assert [len(pack[k]) for k in ('flashcards', 'questions', 'exercises')] == [1, 1, 1]


def test_material_not_backed_by_the_document_is_refused_whole_and_named():
    _, team = account()
    document = processed(team)
    before = len(runtime.content_factory_repository.list_runs(500))
    invented = {'front': 'Rôle ?', 'back': 'Aucun.', 'quote': 'Une phrase absente de ce document'}
    refused = send(team, document, flashcards=[*MATERIAL['flashcards'], invented])
    assert refused.status_code == 422 and refused.json()['detail'] == 'prepared_material_refused: flashcards 2'
    assert send(team, document, **{name: [] for name in MATERIAL}).json()['detail'] == 'prepared_material_empty'
    assert len(runtime.content_factory_repository.list_runs(500)) == before
    assert client.post('/v1/content-factory/prepared', json={'document_id': document}).status_code == 401
