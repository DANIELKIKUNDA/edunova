"""Adversarial faculty boundary on the canonical Phase 14 service.

Frontend hiding a course is NEVER an authorization mechanism.
"""
from app.modules.campus.application.access import CampusAccessQueries
import pytest
from app.modules.campus.domain.model import CampusRole, MembershipState
from split_services import pedagogical_intelligence_service


class Row:
    def __init__(self, **kw): self.__dict__.update(kw)


class Campus:
    def membership(self, iid, actor):
        return Row(role=CampusRole.FACULTY_ADMIN, state=MembershipState.ACTIVE, unit_id='science')
    def list_units(self, iid): return [Row(id='science', parent_id=None), Row(id='biology', parent_id='science'), Row(id='law', parent_id=None)]
    def cohort(self, iid, cid): return Row(program_unit_id=cid, academic_period_id='y', active=True)


class Teaching:
    def offering(self, iid, oid): return Row(id=oid, cohort_id='biology' if oid.startswith('authorized') else 'law') if iid == 'uni1' else None
    def assignment(self, oid, actor): return None


class Repo:
    def offering_signal(self, *_args, **_kw):
        return {'curriculum_course_id': 'course1'}
    def upsert_objective(self, *_args): pass
    def map_question(self, *_args): pass
    def bind_blueprint(self, *_args): pass


def test_faculty_admin_cannot_modify_another_faculty_objective():
    teaching=Teaching()
    service=pedagogical_intelligence_service(Repo(), CampusAccessQueries(Campus()), teaching)
    with pytest.raises(PermissionError,match='pedintel_teaching_staff_required'):
        service.register_objective('faculty_staff','uni1','foreign-faculty-offering','obj','Title')
    with pytest.raises(PermissionError,match='pedintel_teaching_staff_required'):
        service.map_question('faculty_staff','uni1','foreign-faculty-offering','obj','q1')
    with pytest.raises(PermissionError,match='pedintel_teaching_staff_required'):
        service.bind_blueprint('faculty_staff','uni1','foreign-faculty-offering','b1')


def test_faculty_admin_can_edit_only_a_scoped_offering():
    service=pedagogical_intelligence_service(Repo(), CampusAccessQueries(Campus()), Teaching())
    result=service.register_objective('faculty_staff','uni1','authorized-faculty-offering','obj','Titre')
    assert result['objective_id']=='obj'


def test_faculty_scope_fails_closed_without_a_unit():
    class NoUnit(Campus):
        def membership(self, iid, actor): return Row(role=CampusRole.FACULTY_ADMIN, state=MembershipState.ACTIVE, unit_id=None)
    service=pedagogical_intelligence_service(Repo(), CampusAccessQueries(NoUnit()), Teaching())
    with pytest.raises(PermissionError):
        service.register_objective('faculty_staff','uni1','authorized-faculty-offering','obj','Titre')
