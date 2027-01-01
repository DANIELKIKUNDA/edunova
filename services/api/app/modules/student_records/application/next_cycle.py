"""Our own graduates enter another programme: the same file, the same number, a new cycle."""
from __future__ import annotations

from typing import Protocol

from app.modules.access_control.application.contracts import Permission as P
from app.modules.student_holds.application.contracts import Process
from app.modules.student_records.domain.cycles import ensure_chosen, ensure_entrance, ensure_graduate, still_to_come
from app.modules.student_records.domain.policies import ensure_may, ensure_member
from app.modules.student_records.domain.student_lists import Place
from app.shared.application.ports.unit_of_work import transactional


class Programmes(Protocol):
    def begins_programme(self, institution_id: str, cohort_id: str, curriculum_id: str) -> bool: ...


class Degrees(Protocol):
    def all_standing(self, institution_id: str) -> dict: ...


class NextCycleReader:
    def __init__(self, repo, access, academic, rights, programmes: Programmes, now):
        self.repo = repo
        self.access = access
        self.academic = academic
        self.rights = rights
        self.programmes = programmes
        self.now = now

    def rights_of(self, actor_id, institution_id):
        ensure_member(self.access.active_member(institution_id, actor_id))
        rights = self.rights.rights_of(institution_id, actor_id)
        units = rights.units_for(P.RECORDS_MATRICULATE)
        ensure_may(units is None or units)
        return rights

    def entrances(self, actor_id, institution_id):
        """The promotions where a programme begins, in a year that is not over."""
        rights, today, found = self.rights_of(actor_id, institution_id), self.now().date(), {}
        for c in self.access.active_cohorts(institution_id):
            plan = self.academic.cohort_curriculum_id(institution_id, c.id)
            if (plan and rights.allows_for(P.RECORDS_MATRICULATE, c.program_unit_id)
                    and still_to_come(self.access.period(institution_id, c.academic_period_id).ends_on, today)
                    and self.programmes.begins_programme(institution_id, c.id, plan)):
                found[c.id] = Place(c.id, c.name, c.level, c.program_unit_id, c.academic_period_id, plan)
        return found


class NextCycleQueries:
    def __init__(self, reader: NextCycleReader, degrees: Degrees):
        self.reader = reader
        self.degrees = degrees

    def entrances(self, actor_id, institution_id):
        """With the name of their year and programme, as people choose them."""
        access = self.reader.access
        return [(p, access.period_label(institution_id, p.academic_year_id).name,
                 access.unit_label(institution_id, p.program_unit_id).name)
                for p in self.reader.entrances(actor_id, institution_id).values()]

    def graduates(self, actor_id, institution_id):
        """(student, degree) of those who are not studying here any more, the most recent first."""
        rights = self.reader.rights_of(actor_id, institution_id)
        degrees = self.degrees.all_standing(institution_id)
        found = [(s, degrees[s.id]) for s in self.reader.repo.graduates(institution_id)
                 if s.id in degrees and rights.allows_for(P.RECORDS_VIEW, s.program_unit_id)]
        return sorted(found, key=lambda x: x[1].conferred_on, reverse=True)


class NextCycleCommands:
    def __init__(self, reader: NextCycleReader, records, holds, unit_of_work):
        self.reader = reader
        self.records = records
        self.holds = holds
        self.unit_of_work = unit_of_work

    @transactional
    def enter(self, actor_id, institution_id, cohort_id, student_ids):
        """(registered, held). Any other refusal stops everything: nobody is registered by half."""
        ensure_chosen(student_ids)
        place = ensure_entrance(cohort_id, self.reader.entrances(actor_id, institution_id))
        entered, held = [], []
        for student_id in sorted(set(student_ids)):
            student = self.reader.repo.get_for_update(student_id)
            ensure_graduate(student, institution_id)
            if self._is_held(institution_id, student_id):
                held.append(student)
            else:
                entered.append(self.records.start_cycle(actor_id, institution_id, student, place))
        return entered, held

    def _is_held(self, institution_id, student_id):
        try:
            self.holds.ensure_clear(institution_id, student_id, Process.REGISTRATION)
        except (PermissionError, ValueError):
            return True
        return False
