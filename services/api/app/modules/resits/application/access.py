"""Filling a resit sheet is entering marks, opening one is the work of whoever calls the jury."""
from app.modules.access_control.application.contracts import may
from app.modules.resits.domain.policies import ensure_allowed, ensure_member, is_teacher


class ResitAccess:
    def __init__(self, campus, teaching):
        self.campus = campus
        self.teaching = teaching

    def member(self, actor_id, institution_id):
        member = self.campus.active_member(institution_id, actor_id)
        ensure_member(member)
        return member

    def _unit(self, institution_id, cohort_id):
        def find():
            cohort = self.campus.cohort(institution_id, cohort_id)
            return cohort.program_unit_id if cohort else None
        return find

    def over_cohort(self, member, institution_id, cohort_id, permission):
        return may(member, permission, self._unit(institution_id, cohort_id))

    def over_course(self, member, institution_id, session, course, permission):
        given = self.teaching.assignment(course.offering_id, member.account_id) if is_teacher(member.role) else None
        return may(member, permission, self._unit(institution_id, session.cohort_id), teaches=bool(given and given.active))

    def require_cohort(self, actor_id, institution_id, cohort_id, permission):
        ensure_allowed(self.over_cohort(self.member(actor_id, institution_id), institution_id, cohort_id, permission))

    def require_course(self, actor_id, institution_id, session, course, permission):
        ensure_allowed(self.over_course(self.member(actor_id, institution_id), institution_id, session, course, permission))
