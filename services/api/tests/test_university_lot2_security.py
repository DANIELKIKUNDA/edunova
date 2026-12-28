"""Independent regression oracle: admissions and identity data are restricted."""
from uuid import uuid4

import pytest

from app.runtime import runtime
from app.modules.campus.domain.model import CampusRole, UnitKind
from test_phase3_deep_phase4_admission_center import submitted
from test_student_records_phase5 import admitted_student


def member(owner, inst, role, unit=None):
    account = f"lot2-{uuid4().hex}"
    runtime.campus_commands.invite_member(owner, inst.id, account_id=account,
                                          role=role, unit_id=unit)
    runtime.campus_commands.accept_invitation(account, inst.id)
    return account


def test_faculty_cannot_read_or_modify_other_faculty_admission():
    owner, inst, application, document = submitted(f"lot2-{uuid4().hex}")
    review = runtime.admission_center_commands.intake(owner, inst.id, application.id)
    other = runtime.campus_commands.add_unit(owner, inst.id, kind=UnitKind.FACULTY,
                                             name="Autre faculté", code="OTHER")
    actor = member(owner, inst, CampusRole.FACULTY_ADMIN, other.id)
    queries = runtime.admission_center_queries
    commands = runtime.admission_center_commands
    assert not queries.list(actor, inst.id)
    assert queries.dashboard(actor, inst.id)["total"] == 0
    for operation in (
        lambda: queries.timeline(actor, inst.id, review.id),
        lambda: commands.intake(actor, inst.id, application.id),
        lambda: commands.assign(actor, inst.id, review.id, actor, review.row_version),
        lambda: commands.review_document(actor, inst.id, review.id, document.id, "accepted"),
        lambda: commands.mark_complete(actor, inst.id, review.id, review.row_version),
        lambda: commands.request_correction(actor, inst.id, review.id, review.row_version, "Correction"),
    ):
        with pytest.raises(PermissionError):
            operation()
    campaign = runtime.admissions_catalog_repo.campaign_any(application.campaign_id)
    with pytest.raises(PermissionError):
        runtime.admission_campaign_queries.validate(actor, inst.id, campaign.id)
    with pytest.raises(PermissionError):
        runtime.admission_campaign_commands.close(actor, inst.id, campaign.id, campaign.row_version)
    assert runtime.admission_review_repo.get(review.id).row_version == review.row_version


@pytest.mark.parametrize("role", [CampusRole.TEACHER, CampusRole.AUDITOR,
                                  CampusRole.FACULTY_ADMIN, CampusRole.STUDENT])
def test_sensitive_student_dossier_is_not_a_general_campus_directory(role):
    owner, inst, application, review, cohort, student = admitted_student(f"lot2-{uuid4().hex}")
    other = runtime.campus_commands.add_unit(owner, inst.id, kind=UnitKind.FACULTY,
                                             name="Autre faculté", code="OTHER")
    actor = member(owner, inst, role, other.id if role != CampusRole.AUDITOR else None)
    queries = runtime.student_record_queries
    with pytest.raises(PermissionError):
        queries.dossier(actor, inst.id, student.id)
    assert queries.dossier(owner, inst.id, student.id)["student"].id == student.id
    assert queries.my_dossier(application.account_id, inst.id)["student"].id == student.id


def test_closed_review_cannot_be_reopened_or_rewritten():
    owner, inst, application, review, cohort, student = admitted_student(f"lot2-{uuid4().hex}")
    commands = runtime.admission_center_commands
    for operation in (
        lambda: commands.assign(owner, inst.id, review.id, owner, review.row_version),
        lambda: commands.mark_complete(owner, inst.id, review.id, review.row_version),
        lambda: commands.request_correction(owner, inst.id, review.id, review.row_version, "Correction"),
        lambda: commands.decide(owner, inst.id, review.id, review.row_version, "eligible"),
    ):
        with pytest.raises(ValueError):
            operation()
    assert runtime.admission_review_repo.get(review.id).state.value == "admitted"


def test_correction_reopens_then_preserves_both_submission_snapshots():
    owner, inst, application, document = submitted(f"lot2-{uuid4().hex}")
    aid = application.id
    actor = application.account_id
    review = runtime.admission_center_commands.intake(owner, inst.id, aid)
    old = runtime.application_repo.snapshot(aid)
    review = runtime.admission_center_commands.request_correction(
        owner, inst.id, review.id, review.row_version, "Pièce illisible")
    with pytest.raises(ValueError):
        runtime.admission_center_commands.mark_complete(owner, inst.id, review.id, review.row_version)
    draft = runtime.application_repo.get(aid)
    new = runtime.applications_commands.upload(actor, aid, "DIPLOME", "correct.pdf",
                                                "application/pdf", b"%PDF-1.4\ncorrected")
    final = runtime.applications_commands.submit(actor, aid, draft.row_version)
    assert final.state.value == "submitted"
    snapshots = runtime.application_repo.snapshots(aid)
    assert len(snapshots) == 2
    assert snapshots[0] == old
    assert snapshots[1].document_manifest_sha256 != old.document_manifest_sha256
    runtime.admission_center_commands.review_document(owner, inst.id, review.id, new.id, "accepted")
    completed = runtime.admission_center_commands.mark_complete(owner, inst.id, review.id, review.row_version)
    assert completed.state.value == "complete"


def test_admitted_candidate_cannot_withdraw_completed_application():
    owner, inst, application, review, cohort, student = admitted_student(f"lot2-{uuid4().hex}")
    with pytest.raises(ValueError, match="application_admission_final"):
        runtime.applications_commands.withdraw(application.account_id, application.id,
                                                application.row_version)
    assert runtime.application_repo.get(application.id).state.value == "submitted"


def test_withdrawn_application_must_not_be_admitted():
    owner, inst, application, document = submitted(f"lot2-{uuid4().hex}")
    review = runtime.admission_center_commands.intake(owner, inst.id, application.id)
    runtime.applications_commands.withdraw(application.account_id, application.id, application.row_version)
    status = runtime.admission_center_queries.candidate_status(application.account_id, application.id)
    assert status["status"] == "withdrawn"
    with pytest.raises(ValueError):
        runtime.admission_center_commands.review_document(owner, inst.id, review.id, document.id, "accepted")


def test_existing_upload_session_cannot_change_submitted_application():
    owner, inst, application, document = submitted(f"lot2-{uuid4().hex}")
    review = runtime.admission_center_commands.intake(owner, inst.id, application.id)
    runtime.admission_center_commands.request_correction(owner, inst.id, review.id, review.row_version, "Correction")
    candidate = application.account_id
    aid = application.id
    payload = b"%PDF-1.4\nnew"
    session = runtime.applications_commands.begin_upload(candidate, aid, "DIPLOME", "new.pdf",
                                                         "application/pdf", len(payload), 1)
    draft = runtime.application_repo.get(aid)
    runtime.applications_commands.submit(candidate, aid, draft.row_version)
    with pytest.raises(ValueError, match="application_not_editable"):
        runtime.applications_commands.upload_chunk(candidate, aid, session.id, 0, payload)


def test_admission_assignment_and_committee_reject_unrelated_accounts():
    owner, inst, application, doc = submitted(f"lot2-{uuid4().hex}")
    review = runtime.admission_center_commands.intake(owner, inst.id, application.id)
    with pytest.raises(PermissionError):
        runtime.admission_center_commands.assign(owner, inst.id, review.id, 'unknown', review.row_version)
    with pytest.raises(PermissionError):
        runtime.admission_center_commands.create_committee(owner, inst.id, application.campaign_id, 'Jury', owner, ['unknown'], 1)
    choices = runtime.admission_center_queries.eligible_members(owner, inst.id, application.campaign_id)
    assert owner in {x['account_id'] for x in choices}
    assigned = runtime.admission_center_commands.assign(owner, inst.id, review.id, owner, review.row_version)
    assert assigned.assigned_to == owner
    committee = runtime.admission_center_commands.create_committee(owner, inst.id, application.campaign_id, 'Jury', owner, [], 1)
    assert runtime.admission_center_queries.committee_work(owner, inst.id)[0]['id'] == committee.id


def test_eligible_cannot_bypass_verification_and_changed_review_blocks_decision():
    owner, inst, application, doc = submitted(f"lot2-{uuid4().hex}")
    review = runtime.admission_center_commands.intake(owner, inst.id, application.id)
    with pytest.raises(ValueError):
        runtime.admission_center_commands.decide(owner, inst.id, review.id, review.row_version, 'eligible')
    runtime.admission_center_commands.review_document(owner, inst.id, review.id, doc.id, 'accepted')
    review = runtime.admission_center_commands.mark_complete(owner, inst.id, review.id, review.row_version)
    runtime.admission_center_commands.review_document(owner, inst.id, review.id, doc.id, 'correction_required', 'Contrôle modifié')
    with pytest.raises(ValueError, match='not_all_accepted'):
        runtime.admission_center_commands.decide(owner, inst.id, review.id, review.row_version, 'admitted')
