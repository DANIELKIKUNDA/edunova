"""A whole promotion moves to the next year, as its juries decided.

Checking writes nothing. Applying takes every ready student or none, and nobody twice:
someone already registered for the new year is no longer in the list.
"""
from __future__ import annotations

from hashlib import sha256
from typing import Protocol

from app.modules.access_control.application.contracts import Permission as P
from app.modules.jury.application.read_models import YearStanding
from app.modules.student_holds.application.contracts import Process
from app.modules.student_records.domain.policies import ensure_may, ensure_member
from app.modules.student_records.domain.year_moves import (
    Destination, ensure_agreed, ensure_destination, ensure_some_destination, line_for, lines_to_apply, outcome, still_enrolled)
from app.shared.application.ports.unit_of_work import transactional


class Standings(Protocol):
    def of_year(self, institution_id: str, registration) -> YearStanding: ...


def signature(lines):
    return sha256(outcome(lines).encode()).hexdigest()


class YearMoveReader:
    def __init__(self, repo, access, academic, rights, standings: Standings, holds):
        self.repo = repo
        self.access = access
        self.academic = academic
        self.rights = rights
        self.standings = standings
        self.holds = holds

    def _rights(self, actor_id, institution_id):
        ensure_member(self.access.active_member(institution_id, actor_id))
        return self.rights.rights_of(institution_id, actor_id)

    def cohorts(self, actor_id, institution_id):
        """Every promotion this person may re-register from or into."""
        rights = self._rights(actor_id, institution_id)
        units = rights.units_for(P.RECORDS_REENROL)
        ensure_may(units is None or units)
        return tuple(self._destination(institution_id, c) for c in self.access.active_cohorts(institution_id)
                     if rights.allows_for(P.RECORDS_REENROL, c.program_unit_id))

    def _destination(self, institution_id, cohort):
        year = self.access.period(institution_id, cohort.academic_period_id)
        return Destination(cohort.id, cohort.name, cohort.level, cohort.program_unit_id, cohort.academic_period_id,
                           year.starts_on, self.academic.cohort_curriculum_id(institution_id, cohort.id))

    def read(self, actor_id, institution_id, origin_id, upper_id, same_id):
        cohorts = {c.id: c for c in self.cohorts(actor_id, institution_id)}
        ensure_may(all(id in cohorts for id in (origin_id, upper_id, same_id) if id))
        origin, upper, same = cohorts[origin_id], cohorts.get(upper_id), cohorts.get(same_id)
        ensure_some_destination(upper, same)
        ensure_destination(origin, upper, repeat=False)
        ensure_destination(origin, same, repeat=True)
        lines = []
        for student in self.repo.list_by_institution(institution_id):
            if student.cohort_id != origin.id or not student.is_active:
                continue
            registration = self.repo.registration(student.id, origin.academic_year_id)
            if not still_enrolled(registration):
                continue
            line = line_for(student, self.standings.of_year(institution_id, registration), upper, same)
            lines.append(self._against_holds(institution_id, line) if line.is_ready else line)
        return tuple(sorted(lines, key=lambda x: (x.name, x.matricule)))

    def _against_holds(self, institution_id, line):
        try:
            self.holds.ensure_clear(institution_id, line.student_id, Process.REGISTRATION)
        except (PermissionError, ValueError):
            return line.stopped('registration_held')
        return line


class YearMoveQueries:
    def __init__(self, reader: YearMoveReader):
        self.reader = reader

    def cohorts(self, actor_id, institution_id):
        """With the name of their year, as people choose them."""
        return [(c, self.reader.access.period_label(institution_id, c.academic_year_id).name)
                for c in self.reader.cohorts(actor_id, institution_id)]

    def check(self, actor_id, institution_id, origin_id, upper_id=None, same_id=None):
        lines = self.reader.read(actor_id, institution_id, origin_id, upper_id, same_id)
        return lines, signature(lines)


class YearMoveCommands:
    def __init__(self, reader: YearMoveReader, records, unit_of_work):
        self.reader = reader
        self.records = records
        self.unit_of_work = unit_of_work

    @transactional
    def apply(self, actor_id, institution_id, origin_id, upper_id, same_id, agreed):
        """`agreed` is the signature of the check: what was seen is what is written."""
        self.reader.cohorts(actor_id, institution_id)
        self.records.repo.one_list_at_a_time(institution_id)
        lines = self.reader.read(actor_id, institution_id, origin_id, upper_id, same_id)
        ensure_agreed(signature(lines), agreed)
        ready = lines_to_apply(lines)
        for line in ready:
            self.records.move_to_year(actor_id, institution_id, line.student_id, line.destination, line.move)
        return ready
