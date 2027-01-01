"""Reads a promotion that ends. Nothing here writes."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256

from app.modules.access_control.application.contracts import Permission as P
from app.modules.graduation.application.ports import Standings, Students
from app.modules.graduation.domain.completion import (
    CourseFact, YearFacts, completion_of, course_key, finishes_here, is_followed, of_present_cycle)
from app.modules.graduation.domain.model import DegreeTerms
from app.modules.graduation.domain.policies import check_text, ensure_final, ensure_may, ensure_member
from app.modules.jury.application.contracts import honour_on


@dataclass(frozen=True, slots=True)
class EndingCohort:
    id: str
    name: str
    program_unit_id: str
    academic_year_id: str
    is_final: bool


def signature(terms, lines):
    return sha256(check_text(terms, lines).encode()).hexdigest()


class GraduationReader:
    def __init__(self, repo, students: Students, campus, academic, rights, standings: Standings, now):
        self.repo = repo
        self.students = students
        self.campus = campus
        self.academic = academic
        self.rights = rights
        self.standings = standings
        self.now = now

    def rights_of(self, actor_id, institution_id):
        ensure_member(self.campus.active_member(institution_id, actor_id))
        return self.rights.rights_of(institution_id, actor_id)

    def units(self, actor_id, institution_id, permission):
        """None for the whole institution, otherwise the programmes of this person."""
        units = self.rights_of(actor_id, institution_id).units_for(permission)
        ensure_may(units is None or units)
        return units

    def cohorts(self, actor_id, institution_id):
        units = self.units(actor_id, institution_id, P.GRADUATION_VIEW)
        found = []
        for c in self.campus.active_cohorts(institution_id):
            plan = self.academic.cohort_curriculum_id(institution_id, c.id)
            if plan and (units is None or c.program_unit_id in units):
                found.append(EndingCohort(c.id, c.name, c.program_unit_id, c.academic_period_id,
                                          self.standings.ends_programme(institution_id, c.id, plan)))
        return tuple(found)

    def cohort(self, actor_id, institution_id, cohort_id, permission):
        cohort = next((c for c in self.cohorts(actor_id, institution_id) if c.id == cohort_id), None)
        ensure_may(cohort and self.rights_of(actor_id, institution_id).allows_for(permission, cohort.program_unit_id))
        ensure_final(cohort)
        return cohort

    def students_of(self, institution_id, cohort):
        return [s for s in self.students.list_by_institution(institution_id) if s.cohort_id == cohort.id
                and finishes_here(s, self.students.registration(s.id, cohort.academic_year_id))]

    def read(self, institution_id, cohort, terms: DegreeTerms):
        students = self.students_of(institution_id, cohort)
        recognised = self.repo.recognised_credits(institution_id, {s.id: s.cycle for s in students})
        lines = [completion_of(s, self._years(institution_id, s), recognised.get(s.id, 0), terms, honour_on)
                 for s in students]
        return tuple(sorted(lines, key=lambda x: (x.name, x.matricule)))

    def _years(self, institution_id, student):
        courses = self.students.course_registrations(student.id)
        years = []
        for registration in of_present_cycle(student, self.students.registrations(student.id)):
            standing = self.standings.of_year(institution_id, registration)
            years.append(YearFacts(
                standing.verdict, tuple(
                    CourseFact(course_key(c.course_code, c.course_title), c.course_title, c.credits or 0, c.id in standing.earned)
                    for c in courses if c.registration_id == registration.id and is_followed(c)),
                standing.average, standing.weight, standing.honour, standing.scale, standing.evidence))
        return years
