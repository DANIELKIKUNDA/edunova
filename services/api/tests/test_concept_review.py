"""Over HTTP, one editorial member writes concepts and another reviews them."""
import uuid

from fastapi.testclient import TestClient

from app.main import app
from app.modules.editorial.domain.model import EditorialMember, EditorialRole
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.runtime import runtime

client = TestClient(app)


def member(role):
    account = f'{role.value}-{uuid.uuid4().hex}'
    runtime.editorial_repository.save_member(EditorialMember(account, role, True))
    return account


def call(account, path, **kwargs):
    fields = {name: account for name in AuthContext.__dataclass_fields__}
    app.dependency_overrides[current_auth] = lambda: AuthContext(**fields)
    try:
        return client.post('/v1/knowledge-graph' + path, headers={'Idempotency-Key': uuid.uuid4().hex}, **kwargs)
    finally:
        app.dependency_overrides.pop(current_auth, None)


def extraction(author):
    candidate = {'candidate_type': 'node', 'label': 'Cellule ' + uuid.uuid4().hex, 'kind': 'concept',
                 'rationale': 'définie dans le document', 'source_locator': 'p.1', 'confidence': 90}
    response = call(author, '/extractions', json={'source_revision_id': 'rev-1', 'source_sha256': 'a' * 64,
                                                  'candidates': [candidate]})
    assert response.status_code == 200, response.text
    batch = response.json()
    assert call(author, f"/extractions/{batch['batch']['id']}/review").status_code == 200
    return batch['items'][0]['id']


def test_a_second_member_accepts_what_the_first_extracted():
    candidate = extraction(member(EditorialRole.EDITOR))
    response = call(member(EditorialRole.REVIEWER), f'/extraction-candidates/{candidate}/accept')
    assert response.status_code == 200, response.text


def test_nobody_accepts_their_own_extraction():
    owner = member(EditorialRole.OWNER)
    response = call(owner, f'/extraction-candidates/{extraction(owner)}/accept')
    assert response.status_code >= 400 and 'independent_review_required' in response.text


def test_roles_are_enforced():
    editor = member(EditorialRole.EDITOR)
    candidate = extraction(editor)
    assert call(editor, f'/extraction-candidates/{candidate}/accept').status_code == 403
    assert call('outsider', '/nodes', json={'kind': 'concept', 'label': 'x'}).status_code == 403
