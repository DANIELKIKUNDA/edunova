"""A matriculation that fails halfway leaves nothing behind."""
import pytest

from app.runtime import runtime
from test_student_records_cqrs import _ready_to_matriculate


def _boom(*args, **kwargs):
    raise RuntimeError("panne")


@pytest.mark.parametrize("target,method", [
    ("repo", "save_registration"), ("repo", "save_course_registrations"),
    ("repo", "event"), ("audit", "write"),
])
def test_failed_matriculation_writes_nothing(monkeypatch, target, method):
    admin, inst, app, review, cohort = _ready_to_matriculate("uow" + method.replace("_", ""))
    owner = runtime.student_record_repo if target == "repo" else runtime.audit
    original = getattr(owner, method)

    def fail_on_student_record(*args, **kwargs):
        if target == "audit" and kwargs.get("action") != "student.matriculated":
            return original(*args, **kwargs)
        _boom()

    with monkeypatch.context() as broken:
        broken.setattr(owner, method, fail_on_student_record)
        with pytest.raises(RuntimeError, match="panne"):
            runtime.student_record_commands.matriculate(admin, inst.id, review.id, cohort.id)

    assert runtime.student_record_repo.by_account(inst.id, app.account_id) is None
    assert runtime.campus_repo.membership(inst.id, app.account_id) is None
    assert runtime.campus_repo.enrollment(cohort.id, app.account_id) is None

    record = runtime.student_record_commands.matriculate(admin, inst.id, review.id, cohort.id)
    assert record.matricule.endswith("-000001")
