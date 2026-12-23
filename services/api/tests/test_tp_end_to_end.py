"""TP from the teacher to every student and back: roster, notification at
publication, files, hand-in dashboard, AI proposal validated by the teacher,
and course documents sent as files."""
from datetime import UTC, date, datetime, timedelta

import pytest

from app.modules.campus.application.access import CampusAccessQueries
from app.modules.campus.application.service import CampusService
from app.modules.campus.domain.model import *
from app.modules.teaching.application.service import TeachingService
from app.modules.teaching.domain.model import *
from app.modules.assignments.application.service import AssignmentService
from app.modules.assignments.domain.model import *
from app.modules.assignments.infrastructure.ai_grading import LlmGradingAssistant, parse_proposal, pick_grading_provider
from app.modules.assistant.domain.model import ModelProfile, ProviderResult
from app.modules.engagement.application.campus_notifier import CampusNotifier
from app.shared.campus_files import key_under, safe_file_name, sniff_content_type
from test_campus_lot22 import Repo as CampusRepo
from test_teaching_lot23 import Repo as TeachingRepo
from test_assignments_lot24 import Repo as AssignmentRepo

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


class Storage:
    def __init__(self):
        self.files = {}

    def put(self, key, payload, *, content_type):
        self.files[key] = (payload, content_type)

    def read(self, key):
        return self.files[key][0]


class Notifier:
    def __init__(self):
        self.sent = []

    def notify(self, account_ids, **kw):
        ids = list(account_ids)
        self.sent.append((ids, kw))
        return len(ids)


class FakeProvider:
    def __init__(self, text):
        self.text = text
        self.prompts = []

    def generate(self, *, system_prompt, user_prompt, max_output_tokens):
        self.prompts.append(user_prompt)
        return ProviderResult(text=self.text)


def setup():
    clock = [datetime(2026, 12, 14, 8, tzinfo=UTC)]
    now = lambda: clock[0]
    cr = CampusRepo()
    cs = CampusService(cr, now)
    i = cs.create_institution("owner", name="Université", slug="univ")
    p = cs.add_unit("owner", i.id, kind=UnitKind.PROGRAM, name="Électricité", code="ELEC")
    y = cs.add_period("owner", i.id, kind=PeriodKind.ACADEMIC_YEAR, name="2026", starts_on=date(2026, 9, 1), ends_on=date(2027, 7, 1))
    co = cs.create_cohort("owner", i.id, program_unit_id=p.id, academic_period_id=y.id, name="L1", level="L1")
    for a, r in [("teach", CampusRole.TEACHER), ("other_teach", CampusRole.TEACHER), ("ana", CampusRole.STUDENT), ("ben", CampusRole.STUDENT), ("carl", CampusRole.STUDENT)]:
        cs.invite_member("owner", i.id, account_id=a, role=r)
        cs.accept_invitation(a, i.id)
    for stu in ("ana", "ben", "carl"):
        cs.enroll("owner", i.id, cohort_id=co.id, student_account_id=stu)
    cr.enrollments_for_student = lambda ii, a: tuple(x for x in cr.e.values() if x.institution_id == ii and x.student_account_id == a)
    cr.enrollments_for_cohort = lambda c: tuple(x for x in cr.e.values() if x.cohort_id == c)
    tr = TeachingRepo()
    ts = TeachingService(tr,CampusAccessQueries(cr), now)
    c = ts.create_course("owner", i.id, code="ALG", title="Algèbre")
    o = ts.create_offering("owner", i.id, course_id=c.id, cohort_id=co.id, academic_period_id=y.id, label="Algèbre L1")
    ts.assign_teacher("owner", i.id, o.id, teacher_account_id="teach")
    ts.publish_offering("teach", i.id, o.id, 1)
    storage, notifier = Storage(), Notifier()
    s = AssignmentService(AssignmentRepo(), CampusAccessQueries(cr), tr, now)
    names = {"ana": ("Ana Kabila", "M001"), "ben": ("Ben Mutombo", "M002"), "carl": ("Carl Ilunga", "M003")}
    s.people = lambda inst, acc: {"display_name": names.get(acc, (None, None))[0], "matricule": names.get(acc, (None, None))[1]}
    for svc in (s, ts):
        svc.storage, svc.notifier = storage, notifier
    return s, ts, i, o, clock, storage, notifier


def published_tp(s, i, o, clock, **kw):
    a = s.create("teach", i.id, o.id, title="TP équations", instructions="Résoudre 2x+3=7.", due_at=clock[0] + timedelta(days=2), max_score=10, **kw)
    s.add_criterion("teach", i.id, a.id, label="Méthode", max_points=6)
    s.add_criterion("teach", i.id, a.id, label="Résultat", max_points=4)
    return s.publish("teach", i.id, a.id, 1)


def test_teacher_sees_the_whole_promotion_with_names():
    s, ts, i, o, clock, *_ = setup()
    rows = s.offering_students("teach", i.id, o.id)
    assert [r["display_name"] for r in rows] == ["Ana Kabila", "Ben Mutombo", "Carl Ilunga"]
    assert rows[0]["matricule"] == "M001"
    with pytest.raises(PermissionError):
        s.offering_students("ana", i.id, o.id)
    with pytest.raises(PermissionError):
        s.offering_students("other_teach", i.id, o.id)


def test_publishing_tells_every_student_at_once():
    s, ts, i, o, clock, storage, notifier = setup()
    a = published_tp(s, i, o, clock)
    ids, kw = notifier.sent[-1]
    assert sorted(ids) == ["ana", "ben", "carl"]
    assert kw["dedupe_key"] == f"assignment:{a.id}:published"
    assert kw["deep_link"] == f"/campus/tp/{i.id}/{a.id}"
    assert "TP équations" in kw["title"]


def test_scheduled_tp_notification_fires_when_it_opens():
    s, ts, i, o, clock, storage, notifier = setup()
    opens = clock[0] + timedelta(hours=5)
    a = published_tp(s, i, o, clock, opens_at=opens)
    assert a.state == AssignmentState.SCHEDULED
    assert notifier.sent[-1][1]["fire_at"] == opens
    view = s.student_overview("ana", i.id, o.id)
    assert view[0]["can_submit"] is False
    clock[0] = opens + timedelta(minutes=1)
    assert s.student_overview("ana", i.id, o.id)[0]["can_submit"] is True


def test_dashboard_counts_handed_in_late_and_missing():
    s, ts, i, o, clock, storage, notifier = setup()
    a = published_tp(s, i, o, clock)
    board = s.submission_board("teach", i.id, a.id)
    assert board["counts"] == {"students": 3, "submitted": 0, "late": 0, "graded": 0, "not_submitted": 3, "to_validate": 0, "handed_in": 0}
    s.submit("ana", i.id, a.id, text_content="2x=4 donc x=2")
    clock[0] += timedelta(days=3)
    s.submit("ben", i.id, a.id, text_content="x=2")
    board = s.submission_board("teach", i.id, a.id)
    c = board["counts"]
    assert (c["submitted"], c["late"], c["not_submitted"], c["handed_in"]) == (1, 1, 1, 2)
    by_name = {r["display_name"]: r["status"] for r in board["students"]}
    assert by_name == {"Ana Kabila": "submitted", "Ben Mutombo": "late", "Carl Ilunga": "not_submitted"}
    listing = s.teacher_assignments("teach", i.id, o.id)
    assert listing[0]["counts"]["handed_in"] == 2
    with pytest.raises(PermissionError):
        s.submission_board("ana", i.id, a.id)


def test_teacher_list_includes_drafts_but_students_never_see_them():
    s, ts, i, o, clock, *_ = setup()
    s.create("teach", i.id, o.id, title="Brouillon", due_at=clock[0] + timedelta(days=5))
    published_tp(s, i, o, clock)
    assert {x["assignment"].title for x in s.teacher_assignments("teach", i.id, o.id)} == {"Brouillon", "TP équations"}
    assert [x["assignment"].title for x in s.student_overview("ana", i.id, o.id)] == ["TP équations"]


def test_student_uploads_a_file_and_only_owner_and_teacher_can_read_it():
    s, ts, i, o, clock, storage, notifier = setup()
    a = published_tp(s, i, o, clock)
    up = s.upload_attachment("ana", i.id, a.id, filename="../../copie ana.pdf", payload=PDF)
    assert up["ref"].startswith(f"assignments/{i.id}/{a.id}/ana/") and up["name"] == "copie ana.pdf"
    sub = s.submit("ana", i.id, a.id, attachment_refs=[up["ref"]])
    name, ctype, data = s.attachment("teach", i.id, sub.id, 0)
    assert (name, ctype, data) == ("copie ana.pdf", "application/pdf", PDF)
    assert s.attachment("ana", i.id, sub.id, 0)[2] == PDF
    with pytest.raises(PermissionError):
        s.attachment("ben", i.id, sub.id, 0)
    detail = s.submission_detail("teach", i.id, sub.id)
    assert detail["attachments"][0]["downloadable"] is True and detail["student"]["display_name"] == "Ana Kabila"


def test_student_cannot_attach_someone_elses_file_or_a_fake_type():
    s, ts, i, o, clock, *_ = setup()
    a = published_tp(s, i, o, clock)
    up = s.upload_attachment("ana", i.id, a.id, filename="copie.pdf", payload=PDF)
    with pytest.raises(PermissionError):
        s.submit("ben", i.id, a.id, attachment_refs=[up["ref"]])
    with pytest.raises(PermissionError):
        s.submit("ben", i.id, a.id, attachment_refs=[f"assignments/{i.id}/{a.id}/ben/../ana/x.pdf"])
    with pytest.raises(ValueError, match="type_not_allowed"):
        s.upload_attachment("ana", i.id, a.id, filename="virus.pdf", payload=b"MZ\x90\x00 not a pdf")
    with pytest.raises(PermissionError):
        s.upload_attachment("teach", i.id, a.id, filename="copie.pdf", payload=PDF)


def test_ai_proposes_and_teacher_validates_then_results_reach_students():
    s, ts, i, o, clock, storage, notifier = setup()
    a = published_tp(s, i, o, clock)
    sub = s.submit("ana", i.id, a.id, text_content="2x+3=7 donc 2x=4 donc x=2")
    provider = FakeProvider('Voici: {"score": 9.5, "confidence": 0.8, "feedback": "Méthode claire.", "criteria": [{"label": "Méthode", "points": 5.5}, {"label": "Résultat", "points": 4}, {"label": "Inventé", "points": 3}]}')
    s.ai_grader = LlmGradingAssistant(provider)
    g = s.ai_propose_grade("teach", i.id, sub.id)
    assert (g.proposed_score, g.final_score, g.proposal_source, g.confidence) == (9.5, None, "ai_assist", 0.8)
    assert g.criterion_scores == ("Méthode:5.5", "Résultat:4.0")
    assert "Méthode : 6 points" in provider.prompts[0] and "x=2" in provider.prompts[0]
    assert s.submission_board("teach", i.id, a.id)["counts"]["to_validate"] == 1
    s.validate_grade("teach", i.id, sub.id, final_score=9)
    ben = s.submit("ben", i.id, a.id, text_content="x=2")
    s.validate_grade("teach", i.id, ben.id, final_score=7)
    assert s.submission_board("teach", i.id, a.id)["counts"]["graded"] == 2
    x = s.repo.assignment(i.id, a.id)
    x = s.transition("teach", i.id, a.id, to_state="grading", expected_version=x.row_version)
    s.publish_results("teach", i.id, a.id, expected_version=x.row_version)
    ids, kw = notifier.sent[-1]
    assert sorted(ids) == ["ana", "ben"] and kw["title"].startswith("Résultat disponible")
    mine = s.student_overview("ana", i.id, o.id)[0]
    assert mine["result"]["final_score"] == 9 and mine["can_submit"] is False


def test_ai_errors_are_clear_and_never_save_a_grade():
    s, ts, i, o, clock, *_ = setup()
    a = published_tp(s, i, o, clock)
    sub = s.submit("ana", i.id, a.id, text_content="réponse")
    with pytest.raises(ValueError, match="assignment_ai_unavailable"):
        s.ai_propose_grade("teach", i.id, sub.id)
    s.ai_grader = LlmGradingAssistant(FakeProvider("Réponse pédagogique sans JSON"))
    with pytest.raises(ValueError, match="unparseable"):
        s.ai_propose_grade("teach", i.id, sub.id)
    s.ai_grader = LlmGradingAssistant(FakeProvider('{"score": 50}'))
    with pytest.raises(ValueError, match="out_of_range"):
        s.ai_propose_grade("teach", i.id, sub.id)
    assert s.repo.grade_for_submission(sub.id) is None


def test_pick_grading_provider_prefers_reasoning():
    flash, reason = object(), object()
    providers = {("p", "flash"): flash, ("p", "reason"): reason}
    profiles = [ModelProfile(provider="p", model="flash", quality_tier=3, cost_units=1, max_context_tokens=8000, capabilities=frozenset({"chat"})),
                ModelProfile(provider="p", model="reason", quality_tier=2, cost_units=2, max_context_tokens=8000, capabilities=frozenset({"chat", "reasoning"}))]
    assert pick_grading_provider(providers, profiles) is reason
    assert pick_grading_provider({}, profiles) is None


def test_teacher_sends_a_pdf_course_and_enrolled_students_download_it():
    s, ts, i, o, clock, storage, notifier = setup()
    r = ts.upload_resource_file("teach", i.id, o.id, title="Chapitre 1", filename="chap1.pdf", payload=PDF, publish=True)
    assert r.state == ResourceState.PUBLISHED and r.resource_type == "file"
    ids, kw = notifier.sent[-1]
    assert sorted(ids) == ["ana", "ben", "carl"] and "Chapitre 1" in kw["title"]
    assert ts.resource_file("ben", i.id, r.id) == ("chap1.pdf", "application/pdf", PDF)
    detail = ts.offering_detail("ben", i.id, o.id)
    assert [x.id for x in detail["resources"]] == [r.id]
    with pytest.raises(PermissionError):
        ts.resource_file("other_teach", i.id, r.id)
    with pytest.raises(PermissionError):
        ts.upload_resource_file("ana", i.id, o.id, title="x", filename="x.pdf", payload=PDF)


def test_draft_course_file_stays_hidden_from_students():
    s, ts, i, o, clock, storage, notifier = setup()
    r = ts.upload_resource_file("teach", i.id, o.id, title="", filename="photo tableau.png", payload=PNG, publish=False)
    assert r.title == "photo tableau" and not notifier.sent
    with pytest.raises(PermissionError):
        ts.resource_file("ana", i.id, r.id)
    assert ts.resource_file("teach", i.id, r.id)[1] == "image/png"


def test_link_resources_are_not_served_as_files():
    s, ts, i, o, clock, storage, notifier = setup()
    r = ts.add_resource("teach", i.id, o.id, title="Site", resource_type="link", uri="https://example.org/cours.pdf")
    ts.publish_resource("teach", i.id, r.id, 1)
    with pytest.raises(ValueError, match="not_a_file"):
        ts.resource_file("ana", i.id, r.id)


def test_file_helpers_refuse_escapes_and_trust_content_not_names():
    assert sniff_content_type(PDF) == "application/pdf" and sniff_content_type(b"<html>") is None
    assert safe_file_name("C:\\Users\\x\\cours.exe", "application/pdf") == "cours.pdf"
    assert key_under("campus-file://teaching/i/o/r/a.pdf", "teaching/i/o/") == "teaching/i/o/r/a.pdf"
    assert key_under("teaching/i/o/../p/a.pdf", "teaching/i/o/") is None
    assert key_under("teaching/i/other/a.pdf", "teaching/i/o/") is None


def test_campus_notifier_respects_engagement_and_never_raises():
    class Engagement:
        def __init__(self):
            self.intents = []

        def schedule(self, intent):
            if intent.account_id == "boom":
                raise RuntimeError("db down")
            self.intents.append(intent)
            return intent.account_id != "muted"

    e = Engagement()
    now = datetime(2026, 12, 14, 8, tzinfo=UTC)
    n = CampusNotifier(e, lambda: now)
    accepted = n.notify(["ana", "muted", "boom", "ana"], title="T", body="B", dedupe_key="k", deep_link="/x", fire_at=now - timedelta(hours=1))
    assert accepted == 1 and len(e.intents) == 2
    assert all(x.fire_at == now and x.channel.value == "push" for x in e.intents)


def test_parse_proposal_ignores_unknown_criteria():
    p = parse_proposal('{"score": "8", "feedback": "ok", "criteria": [{"label": "A", "points": 3}, {"label": "Z", "points": 9}]}', max_score=10, criteria_labels=["A"])
    assert p == {"score": 8.0, "confidence": None, "feedback": "ok", "criteria": [{"label": "A", "points": 3.0}]}
