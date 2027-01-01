"""Audit works in every context, and publication of marks is all or nothing."""
import pytest

from marks import exempt
from app.runtime import runtime


def test_audit_accepts_the_record_form():
    runtime.audit.record(actor_id="a", action="x.done", target_type="thing", target_id="audit-1", metadata={"k": 1})
    events = runtime.audit.list_for_entity(entity_type="thing", entity_id="audit-1")
    assert [e["action"] for e in events] == ["x.done"]


def _locked_gradebook(seed):
    from test_student_records_phase5 import admitted_student
    admin, inst, app, review, cohort, student = admitted_student(seed)
    line = runtime.academic_catalog_repo.courses(student.curriculum_id)[0]
    course = runtime.teaching_commands.create_course(admin, inst.id, code="C" + seed, title="Cours")
    offering = runtime.teaching_commands.create_offering(admin, inst.id, course_id=course.id, cohort_id=cohort.id,
                                                academic_period_id=cohort.academic_period_id, label="A")
    runtime.academic_delivery_commands.bind_offering(admin, inst.id, offering.id, line.id)
    book = runtime.gradebook_commands
    grades = book.create(admin, inst.id, offering.id)
    exam = book.add_component(admin, inst.id, grades.id, title="Examen", kind="exam", weight_percent=100, max_score=20)
    opened = book.open(admin, inst.id, grades.id, grades.row_version)
    book.set_mark(admin, inst.id, grades.id, exam.id, app.account_id, score=15)
    locked = book.lock(admin, inst.id, grades.id, opened.row_version)
    return admin, inst, app, student, cohort, locked


def test_failed_publication_keeps_marks_unpublished_then_jury_can_deliberate(monkeypatch):
    admin, inst, app, student, cohort, locked = _locked_gradebook("pubjury")

    def state():
        return (runtime.gradebook_repo.gradebook(inst.id, locked.id).state.value,
                [c.state.value for c in runtime.student_record_repo.course_registrations(student.id)])

    before = state()

    def boom(*args, **kwargs):
        raise RuntimeError("panne")

    with monkeypatch.context() as broken:
        broken.setattr(runtime.academic_delivery_repo, "save_published_result", boom)
        with pytest.raises(RuntimeError, match="panne"):
            runtime.gradebook_commands.publish(admin, inst.id, locked.id, locked.row_version)
    assert state() == before

    runtime.gradebook_commands.publish(admin, inst.id, locked.id, locked.row_version)
    assert state()[0] == "published" and "validated" in state()[1]

    jury = runtime.jury_commands
    exempt(student.id, runtime.academic_catalog_repo.courses(student.curriculum_id)[0].id)
    session = jury.create(admin, inst.id, cohort.id, cohort.academic_period_id, student.curriculum_id, "Ordinaire", 0)
    jury.add_member(admin, inst.id, session.id, admin, "president")
    jury.evaluate(admin, inst.id, session.id, student.id, "vérifié")
    jury.vote(admin, inst.id, session.id, student.id, "approve", "conforme")
    jury.lock(admin, inst.id, session.id, session.row_version)
    jury.generate_minutes(admin, inst.id, session.id)
    published = jury.publish(admin, inst.id, session.id, session.row_version + 1)
    assert published.state.value == "published"
    assert runtime.jury_queries.outcomes(admin, inst.id, session.id)
