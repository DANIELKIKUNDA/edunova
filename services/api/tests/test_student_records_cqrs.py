"""Matriculation is refused before anything is written, and reads stay read-only."""
import pytest

from app.modules.campus.domain.model import CampusRole
from app.modules.student_records.application.queries import StudentRecordQueries
from app.runtime import runtime
from test_phase4_max_depth import complete_review


def _ready_to_matriculate(seed):
    admin, inst, app, review = complete_review(seed)
    review = runtime.admission_center_commands.decide(admin, inst.id, review.id, review.row_version, "admitted")
    campaign = runtime.admissions_catalog_repo.campaign_any(app.campaign_id)
    cohort = runtime.campus_commands.create_cohort(admin, inst.id, program_unit_id=campaign.program_unit_id,
                                          academic_period_id=campaign.academic_year_id,
                                          name="Promotion " + seed, level="BAC1")
    runtime.academic_catalog_commands.bind_cohort(admin, inst.id, campaign.curriculum_id, cohort.id)
    return admin, inst, app, review, cohort


def test_incompatible_campus_role_leaves_no_student_record():
    admin, inst, app, review, cohort = _ready_to_matriculate("cqrsrole")
    runtime.campus_commands.invite_member(admin, inst.id, account_id=app.account_id, role=CampusRole.TEACHER)
    runtime.campus_commands.accept_invitation(app.account_id, inst.id)

    with pytest.raises(ValueError, match="incompatible_campus_role"):
        runtime.student_record_commands.matriculate(admin, inst.id, review.id, cohort.id)

    assert runtime.student_record_repo.by_account(inst.id, app.account_id) is None


def test_queries_expose_no_command():
    public = {n for n in vars(StudentRecordQueries) if not n.startswith("_")}
    assert public == {"dossier", "my_dossier", "list"}
