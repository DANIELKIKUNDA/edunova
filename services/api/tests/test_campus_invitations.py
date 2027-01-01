"""Inviting by e-mail or phone: the code works once, for one person, for a while."""
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.modules.campus.domain.invitations import LIFETIME, masked, normal_contact
from app.modules.campus.domain.model import CampusRole, MembershipState, UnitKind
from app.modules.campus.infrastructure.invitations_repo import InvitationRow
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from app.modules.identity.application.inputs import RegisterInput
from app.runtime import runtime

client = TestClient(app)
V1 = '/v1/campus'


@pytest.fixture(autouse=True)
def signed_out():
    yield
    app.dependency_overrides.pop(current_auth, None)


def account(name, email=None, phone=None):
    return runtime.identity_commands.register(RegisterInput(
        display_name=name, password='Mot-de-passe-1', email=email, phone_number=phone))[0].id


def post(actor, path, body):
    app.dependency_overrides[current_auth] = lambda: AuthContext(account_id=actor)
    return client.post(V1 + path, json=body)


def pending(actor, iid):
    app.dependency_overrides[current_auth] = lambda: AuthContext(account_id=actor)
    return client.get(f'{V1}/institutions/{iid}/invitations')


@contextmanager
def later(delay):
    both = (runtime.invitation_commands, runtime.invitation_queries)
    usual = both[0].now
    try:
        for service in both:
            service.now = lambda: datetime.now(UTC) + delay
        yield
    finally:
        for service in both:
            service.now = usual


def school():
    key = uuid4().hex[:8]
    owner = account('Responsable', f'owner-{key}@example.test')
    iid = runtime.campus_commands.create_institution(owner, name='Institut', slug=f'inv-{key}').id
    return key, owner, iid


def invite(actor, iid, *contacts, role='teacher', unit_id=None):
    return post(actor, f'/institutions/{iid}/invitations', {'contacts': contacts, 'role': role, 'unit_id': unit_id})


def test_one_person_has_one_spelling():
    assert normal_contact(' Prof.Rose@Example.CD ', 'CD') == 'prof.rose@example.cd'
    for typed in ('0970 123 456', '+243 970 123 456', '00243-970-123-456'):
        assert normal_contact(typed, 'CD') == '+243970123456'
    for wrong in ('rose', 'rose@', 'a@b', '12', '970123456', 'a@b.cd, c@d.cd'):
        with pytest.raises(ValueError):
            normal_contact(wrong, 'CD')
    assert masked('prof.rose@example.cd') == 'p…@example.cd' and masked('+243970123456') == '+243…56'


def test_several_people_are_invited_at_once_then_join_with_their_code():
    key, owner, iid = school()
    phone = '097' + str(int(key, 16))[-7:].zfill(7)
    sent = invite(owner, iid, f'Rose-{key}@example.test', phone, f'rose-{key}@example.test')
    assert sent.status_code == 200, sent.text
    assert [x['contact'] for x in sent.json()] == [f'rose-{key}@example.test', f'+243{phone[1:]}']
    codes = [x['code'] for x in sent.json()]
    assert len(pending(owner, iid).json()) == 2 and 'code' not in pending(owner, iid).json()[0]

    rose = account('Rose', f'rose-{key}@example.test')  # the account is created after the invitation
    seen = post(rose, '/invitations/preview', {'code': codes[0]}).json()
    assert (seen['institution'], seen['role'], seen['for_me']) == ('Institut', 'teacher', True)
    joined = post(rose, '/invitations/accept', {'code': f'{codes[0][:4]} {codes[0][4:8]}-{codes[0][8:]}'.lower()})
    assert joined.json() == {'institution_id': iid, 'institution': 'Institut', 'role': 'teacher'}
    assert runtime.campus_repo.membership(iid, rose).state == MembershipState.ACTIVE
    assert post(rose, '/invitations/accept', {'code': codes[0]}).status_code == 409  # only once

    paul = account('Paul', phone=f'+243 {phone[1:]}')  # typed another way
    assert post(paul, '/invitations/accept', {'code': codes[1]}).status_code == 200
    assert pending(owner, iid).json() == []


def test_a_code_in_the_wrong_hands_opens_nothing():
    key, owner, iid = school()
    code = invite(owner, iid, f'rose-{key}@example.test').json()[0]['code']
    thief = account('Autre', f'autre-{key}@example.test')
    seen = post(thief, '/invitations/preview', {'code': code}).json()
    assert seen['for_me'] is False and seen['contact'] == 'r…@example.test'
    refused = post(thief, '/invitations/accept', {'code': code})
    assert (refused.status_code, refused.json()['detail']) == (422, 'campus_invitation_for_someone_else')
    assert runtime.campus_repo.membership(iid, thief) is None
    assert post(thief, '/invitations/accept', {'code': 'ABCDEFGH2345'}).status_code == 404


def test_the_code_is_never_kept():
    key, owner, iid = school()
    code = invite(owner, iid, f'rose-{key}@example.test').json()[0]['code']
    with runtime.sessions() as s:
        row = s.scalar(select(InvitationRow).where(InvitationRow.institution_id == iid))
        assert code not in {str(getattr(row, c.key)) for c in InvitationRow.__table__.columns}


def test_a_new_code_replaces_the_old_one_and_a_cancelled_or_old_code_is_refused():
    key, owner, iid = school()
    contact = f'rose-{key}@example.test'
    rose = account('Rose', contact)
    first = invite(owner, iid, contact).json()[0]
    second = invite(owner, iid, contact, role='auditor').json()[0]
    assert first['id'] == second['id'] and len(pending(owner, iid).json()) == 1
    assert post(rose, '/invitations/accept', {'code': first['code']}).status_code == 404
    with later(LIFETIME + timedelta(minutes=1)):
        assert pending(owner, iid).json()[0]['expired'] is True
        expired = post(rose, '/invitations/accept', {'code': second['code']})
        assert (expired.status_code, expired.json()['detail']) == (409, 'campus_invitation_expired')
    path = f'/institutions/{iid}/invitations/{second["id"]}/cancel'
    assert post(owner, path, {'expected_version': 1}).status_code == 409
    assert post(owner, path, {'expected_version': 2}).status_code == 200
    assert post(rose, '/invitations/accept', {'code': second['code']}).json()['detail'] == 'campus_invitation_closed'


def test_nobody_invites_above_or_outside_their_reach():
    key, owner, iid = school()
    unit = lambda code: runtime.campus_commands.add_unit(owner, iid, kind=UnitKind.FACULTY, name=code * 3, code=code).id
    mine, other = unit('MIN'), unit('OTH')
    dean = account('Doyenne', f'dean-{key}@example.test')
    assert invite(owner, iid, f'dean-{key}@example.test', role='faculty_admin').status_code == 422  # needs a faculty
    code = invite(owner, iid, f'dean-{key}@example.test', role='faculty_admin', unit_id=mine).json()[0]['code']
    post(dean, '/invitations/accept', {'code': code})
    assert invite(dean, iid, f'a-{key}@example.test', unit_id=mine).status_code == 200
    assert invite(dean, iid, f'b-{key}@example.test', unit_id=other).status_code == 403
    assert invite(dean, iid, f'b-{key}@example.test').status_code == 403
    assert invite(dean, iid, f'b-{key}@example.test', role='rector', unit_id=mine).status_code == 403
    invite(owner, iid, f'c-{key}@example.test', unit_id=other)
    assert [x['contact'] for x in pending(dean, iid).json()] == [f'a-{key}@example.test']
    assert invite(dean, iid, f'c-{key}@example.test', unit_id=mine).status_code == 403  # waits elsewhere
    stranger = account('Passant', f'x-{key}@example.test')
    assert pending(stranger, iid).status_code == 403 and invite(stranger, iid, 'a@b.cd').status_code == 403


def test_an_invitation_ends_with_the_right_of_the_person_who_sent_it():
    key, owner, iid = school()
    admin, rose = account('Admin', f'admin-{key}@example.test'), account('Rose', f'rose-{key}@example.test')
    code = invite(owner, iid, f'admin-{key}@example.test', role='admin').json()[0]['code']
    post(admin, '/invitations/accept', {'code': code})
    code = invite(admin, iid, f'rose-{key}@example.test').json()[0]['code']
    runtime.campus_commands.set_member_state(owner, iid, admin, MembershipState.REVOKED, 1)
    assert post(rose, '/invitations/accept', {'code': code}).json()['detail'] == 'campus_invitation_closed'


def test_someone_suspended_does_not_come_back_with_an_older_code():
    key, owner, iid = school()
    rose = account('Rose', f'rose-{key}@example.test')
    runtime.campus_commands.invite_member(owner, iid, account_id=rose, role=CampusRole.TEACHER)
    runtime.campus_commands.accept_invitation(rose, iid)
    code = invite(owner, iid, f'rose-{key}@example.test').json()[0]['code']
    assert post(rose, '/invitations/accept', {'code': code}).json()['detail'] == 'campus_member_already_active'
    member = runtime.campus_repo.membership(iid, rose)
    runtime.campus_commands.set_member_state(owner, iid, rose, MembershipState.SUSPENDED, member.row_version)
    assert post(rose, '/invitations/accept', {'code': code}).status_code == 409
    fresh = invite(owner, iid, f'rose-{key}@example.test').json()[0]['code']
    assert post(rose, '/invitations/accept', {'code': fresh}).status_code == 200


def test_one_wrong_address_sends_nothing():
    key, owner, iid = school()
    assert invite(owner, iid, f'rose-{key}@example.test', 'pas une adresse').status_code == 422
    assert pending(owner, iid).json() == []


def test_codes_cannot_be_guessed_by_trying():
    _, owner, _ = school()
    answers = {post(owner, '/invitations/preview', {'code': f'ABCDEFGH{n:04}'}).status_code for n in range(21)}
    assert answers == {404, 429}
