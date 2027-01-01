from __future__ import annotations

from uuid import uuid4

from app.modules.access_control.application.contracts import Permission as P
from app.modules.graduation.application.ports import DiplomaRevocation, Records
from app.modules.graduation.application.reader import GraduationReader, signature
from app.modules.graduation.domain.model import Award, AwardState, DegreeTerms, PriorCredits
from app.modules.graduation.domain.policies import (
    ensure_agreed, ensure_found, ensure_may, ensure_students_chosen, lines_to_confer)
from app.shared.application.ports.unit_of_work import transactional


class GraduationCommands:
    def __init__(self, reader: GraduationReader, repo, records: Records, diplomas: DiplomaRevocation, unit_of_work, now,
                 audit=None):
        self.reader = reader
        self.repo = repo
        self.records = records
        self.diplomas = diplomas
        self.unit_of_work = unit_of_work
        self.now = now
        self.audit = audit

    def _audit(self, actor_id, action, entity_id, **metadata):
        if self.audit:
            self.audit.write(actor_id=actor_id, action=f'graduation.{action}', entity_type='degree', entity_id=entity_id,
                             metadata=metadata)

    @transactional
    def recognise(self, actor_id, institution_id, cohort_id, student_ids, credits, reason):
        """Years made before EduNova, or elsewhere. The same credits for each student chosen."""
        cohort = self.reader.cohort(actor_id, institution_id, cohort_id, P.GRADUATION_CREDITS)
        cycles = {s.id: s.cycle for s in self.reader.students_of(institution_id, cohort)}
        ensure_students_chosen(student_ids, cycles)
        for student_id in dict.fromkeys(student_ids):
            self.repo.recognise(PriorCredits.recognise(
                uuid4().hex, institution_id, student_id, credits, reason, actor_id, self.now(),
                cycles[student_id]))
            self._audit(actor_id, 'credits_recognised', student_id, credits=credits, reason=reason.strip())
        return len(set(student_ids))

    @transactional
    def confer(self, actor_id, institution_id, cohort_id, grade, title, required_credits, honour_basis, conferred_on,
               agreed):
        """Every student who is ready, or none. `agreed` is the signature of the check."""
        cohort = self.reader.cohort(actor_id, institution_id, cohort_id, P.GRADUATION_CONFER)
        now = self.now()
        terms = DegreeTerms.of(grade, title, required_credits, honour_basis, conferred_on, now.date())
        rank = self.repo.next_rank(institution_id, conferred_on.year)
        lines = self.reader.read(institution_id, cohort, terms)
        ensure_agreed(signature(terms, lines), agreed)
        awards = [Award(
            uuid4().hex, institution_id, line.student_id, cohort.program_unit_id, cohort.id, cohort.academic_year_id,
            conferred_on.year, rank + n, terms.grade, terms.title, conferred_on, line.credits, terms.required_credits,
            line.average, line.honour, signature(terms, [line]), AwardState.CONFERRED, actor_id, now,
            cycle=line.cycle)
            for n, line in enumerate(lines_to_confer(lines))]
        self.repo.add(awards)
        for award in awards:
            self.records.graduate(actor_id, institution_id, award.student_id, f'{award.title} · {award.register_number}')
            self._audit(actor_id, 'conferred', award.id, register=award.register_number, title=award.title)
        return awards

    @transactional
    def withdraw(self, actor_id, institution_id, award_id, reason):
        """An error, or a fraud: the degree no longer stands, its diploma is revoked and the file reopens."""
        award = self.repo.award_for_update(institution_id, award_id)
        rights = self.reader.rights_of(actor_id, institution_id)
        ensure_may(rights.allows_for(P.GRADUATION_WITHDRAW, award.program_unit_id if award else None))
        after = ensure_found(award).withdrawn(actor_id, reason, self.now())
        self.repo.update(after)
        self.diplomas.revoke_diploma_of(actor_id, institution_id, award_id, after.withdrawal_reason)
        self.records.reopen_graduate(actor_id, institution_id, award.student_id, award.cycle, after.withdrawal_reason)
        self._audit(actor_id, 'withdrawn', award_id, reason=after.withdrawal_reason)
        return after
