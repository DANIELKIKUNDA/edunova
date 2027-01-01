from __future__ import annotations

from app.modules.access_control.application.contracts import Permission as P
from app.modules.graduation.application.contracts import ConferredDegree
from app.modules.graduation.application.ports import Diplomas
from app.modules.graduation.application.reader import GraduationReader, signature
from app.modules.graduation.domain.model import USUAL_CREDITS, DegreeTerms
from app.modules.graduation.domain.policies import ensure_member


def published(award):
    return ConferredDegree(award.id, award.student_id, award.title, award.register_number, award.conferred_on,
                           award.honour, award.credits_earned, award.evidence_hash)


class DegreeRegister:
    """What the other contexts may ask: does a degree stand?"""
    def __init__(self, repo):
        self.repo = repo

    def standing(self, institution_id, student_id):
        award = self.repo.standing_award(institution_id, student_id)
        return published(award) if award else None

    def all_standing(self, institution_id):
        """{student: the last degree}."""
        return {a.student_id: published(a) for a in reversed(self.repo.awards(institution_id)) if a.is_conferred}

    def many(self, institution_id, award_ids):
        return tuple(published(a) for a in self.repo.awards(institution_id, ids=award_ids) if a.is_conferred)


class GraduationQueries:
    def __init__(self, reader: GraduationReader, repo, diplomas: Diplomas):
        self.reader = reader
        self.repo = repo
        self.diplomas = diplomas

    def cohorts(self, actor_id, institution_id):
        """The promotions that end a programme, with what is usually asked and the last title given."""
        campus = self.reader.campus
        titles = self.repo.last_titles(institution_id)
        return [{'cohort': c, 'year': campus.period_label(institution_id, c.academic_year_id).name,
                 'programme': campus.unit_label(institution_id, c.program_unit_id).name,
                 'last_title': titles.get(c.program_unit_id)}
                for c in self.reader.cohorts(actor_id, institution_id) if c.is_final]

    def usual_credits(self):
        return USUAL_CREDITS

    def check(self, actor_id, institution_id, cohort_id, grade, title, required_credits, honour_basis, conferred_on):
        cohort = self.reader.cohort(actor_id, institution_id, cohort_id, P.GRADUATION_VIEW)
        terms = DegreeTerms.of(grade, title, required_credits, honour_basis, conferred_on, self.reader.now().date())
        lines = self.reader.read(institution_id, cohort, terms)
        return lines, signature(terms, lines)

    def register(self, actor_id, institution_id):
        """Every line, withdrawn ones included, the most recent first."""
        units = self.reader.units(actor_id, institution_id, P.GRADUATION_VIEW)
        awards = [a for a in self.repo.awards(institution_id) if units is None or a.program_unit_id in units]
        return self._shown(institution_id, awards)

    def _shown(self, institution_id, awards):
        diplomas = self.diplomas.diplomas_of(institution_id, [a.id for a in awards])
        students = {a.student_id: self.reader.students.get(a.student_id) for a in awards}
        return [{'award': a, 'diploma_id': diplomas.get(a.id), 'matricule': students[a.student_id].matricule,
                 'name': f'{students[a.student_id].family_name} {students[a.student_id].given_names}'.strip()}
                for a in awards]

    def mine(self, actor_id, institution_id):
        ensure_member(self.reader.campus.active_member(institution_id, actor_id))
        student = self.reader.students.by_account(institution_id, actor_id)
        awards = self.repo.awards(institution_id, student_id=student.id) if student else ()
        return self._shown(institution_id, [a for a in awards if a.is_conferred])
