"""Block A: reported defects, each one closed with its proof."""
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.runtime import runtime
from app.modules.campus.domain.model import CampusRole
from app.modules.campus_services.domain.physical_library import PhysicalCopy
from test_phase3_deep_phase4_admission_center import submitted
from test_phase4_max_depth import complete_review
from test_phase16_physical_library_v0_51_1 import library, provision, NOW  # noqa: F401
from test_teaching_lot23 import Repo as TeachingRepo
from test_campus_operations_lot26 import Repo as OperationsRepo


# --- teaching / campus_operations: a withdrawn teacher assignment grants nothing ---

def withdrawn_lead():
    from app.modules.teaching.domain.model import TeacherAssignment, TeacherRole
    repo = TeachingRepo()
    repo.save_assignment(TeacherAssignment('as', 'i', 'o', 't', TeacherRole.LEAD, False, NOW))
    return repo


def campus_of(role):
    return SimpleNamespace(active_member=lambda i, a: SimpleNamespace(role=role, account_id=a, unit_id=None),
                           is_institution_active=lambda i: True)


def test_withdrawn_lead_teacher_cannot_approve_a_syllabus():
    from app.modules.teaching.domain.model import Syllabus, SyllabusState, SyllabusTopic
    from split_services import teaching_service
    repo = withdrawn_lead()
    syllabus = Syllabus.draft('sy', 'i', 'o', (), title='T', overview='', learning_outcomes=(),
                              created_by='t', now=NOW)
    repo.save_syllabus(syllabus)
    repo.save_topic(SyllabusTopic.add('tp', syllabus, (), title='x', description='', learning_objectives=(),
                                      concept_refs=(), planned_minutes=1, now=NOW))
    service = teaching_service(repo, campus_of('teacher'), lambda: NOW)
    with pytest.raises(PermissionError, match='teaching_syllabus_approval_forbidden'):
        service.approve_syllabus('t', 'i', 'sy', 1)
    assert repo.syllabus('i', 'sy').state == SyllabusState.DRAFT


def test_withdrawn_teacher_no_longer_reads_course_announcements():
    from app.modules.campus_operations.domain.model import Announcement
    from split_services import campus_operations_service
    repo = OperationsRepo()
    repo.save_announcement(Announcement.compose('an', 'i', 'o', title='t', body='b', audience='offering',
                                                publish_at=None, created_by='x', clock=lambda: NOW))
    teaching = withdrawn_lead()
    teaching.offering = lambda i, o: SimpleNamespace(cohort_id='c')
    service = campus_operations_service(repo, campus_of('teacher'), teaching, lambda: NOW)
    assert service.announcements('t', 'i') == ()


# --- admissions_center ---

def one_seat_taken():
    from sqlalchemy import update
    from app.modules.admissions_catalog.infrastructure.sqlalchemy_repo import AdmissionCampaignRow
    admin, inst, app, review = complete_review('a-' + uuid4().hex[:8])
    with runtime.sessions() as s:
        s.execute(update(AdmissionCampaignRow).where(AdmissionCampaignRow.id == app.campaign_id).values(capacity=0))
        s.commit()
    return admin, inst, app, review


def test_capacity_is_not_revealed_before_authorization():
    _, inst, _, review = one_seat_taken()
    with pytest.raises(PermissionError):
        runtime.admission_center_commands.decide('outsider', inst.id, review.id, review.row_version, 'admitted')


def test_capacity_is_not_revealed_to_another_institution():
    _, _, _, review = one_seat_taken()
    other, other_inst, *_ = submitted('b-' + uuid4().hex[:8])
    with pytest.raises(ValueError, match='admission_review_not_found'):
        runtime.admission_center_commands.decide(other, other_inst.id, review.id, review.row_version, 'admitted')


def test_committee_cannot_sit_for_another_institution_campaign():
    _, _, app, _ = complete_review('c-' + uuid4().hex[:8])
    other, other_inst, *_ = submitted('d-' + uuid4().hex[:8])
    for campaign_id in (app.campaign_id, 'no-such-campaign'):
        with pytest.raises(ValueError, match='admission_campaign_not_found'):
            runtime.admission_center_commands.create_committee(other, other_inst.id, campaign_id, 'J', other, [], 1)


# --- platform_governance: the owners are locked before they are counted ---

def test_owner_demotion_counts_owners_under_row_locks():
    from sqlalchemy.dialects import postgresql
    from app.modules.platform_governance.domain.model import PlatformRole
    commands = runtime.platform_governance_commands
    first, second = 'po-' + uuid4().hex, 'po-' + uuid4().hex
    commands.bootstrap_owner(first)
    commands.bootstrap_owner(second)
    seen = []

    def record(state):
        if state.is_select:
            seen.append(str(state.statement.compile(dialect=postgresql.dialect())))

    event.listen(Session, 'do_orm_execute', record)
    try:
        commands.grant(first, second, PlatformRole.READ_ONLY_ANALYST, 1)
    finally:
        event.remove(Session, 'do_orm_execute', record)
    assert any('platform_memberships' in q and 'FOR UPDATE' in q and 'ORDER BY' in q for q in seen)


# --- trust_governance: one chain ---

def test_ledger_stays_one_chain_when_events_share_a_timestamp():
    from split_services import trust_governance_service
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.shared.infrastructure.database import Base
    from app.shared.infrastructure.unit_of_work import SessionProvider
    from app.modules.trust_governance.infrastructure.sqlalchemy_repo import SqlTrustGovernanceRepository
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    repo = SqlTrustGovernanceRepository(SessionProvider(sessionmaker(bind=engine, expire_on_commit=False)))
    service = trust_governance_service(repo, lambda: NOW)
    for n in range(12):
        service.record_consent(account_id='a', purpose=f'p{n}', policy_version='1', granted=True)
    events = repo.list_ledger()
    assert len({e.previous_hash for e in events}) == len(events)
    assert service.queries.verify_ledger()


# --- campus_services ---

def test_only_a_taken_barcode_is_reported_as_duplicate(library):
    book, copy = provision(library, barcode='DUP-1')
    with pytest.raises(ValueError, match='campus_library_barcode_already_exists'):
        library.add_copy('admin', 'a', book_id=book.id, barcode='dup-1')
    # Same primary key, different barcode: an integrity failure that is not a duplicate barcode.
    clash = PhysicalCopy.accession(copy.id, 'a', book_id=book.id, barcode='DUP-2', now=NOW)
    with pytest.raises(IntegrityError):
        library.repo.add_copy(clash)
