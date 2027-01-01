"""Enrolling a whole promotion from the list the institution already keeps.

Checking writes nothing. Enrolling takes every new line or none, and does nothing twice:
the same list sent again finds its students already there.
"""
from __future__ import annotations

from hashlib import sha256
from typing import Protocol

from app.modules.access_control.application.contracts import Permission as P
from app.modules.student_records.domain.policies import ensure_may, ensure_member, ensure_record_found, ensure_someone_waits
from app.modules.student_records.domain.student_lists import Place, ensure_agreed, judge, people_to_enrol, read_list
from app.shared.application.ports.unit_of_work import transactional


class ListFiles(Protocol):
    def rows(self, name: str, content: bytes) -> list[tuple]: ...
    def template(self) -> bytes: ...


class StudentAccounts(Protocol):
    def open_account(self, display_name: str) -> str: ...
    def issue_code(self, account_id: str, opened_by: str) -> str | None: ...


def signature(listed):
    return sha256(listed.outcome.encode()).hexdigest()


class StudentListReader:
    """What both sides see of a list, its promotions and the students already there."""

    def __init__(self, repo, access, academic, rights, files: ListFiles, now):
        self.repo = repo
        self.access = access
        self.academic = academic
        self.rights = rights
        self.files = files
        self.now = now

    def ensure_may_enrol(self, actor_id, institution_id):
        ensure_member(self.access.active_member(institution_id, actor_id))
        rights = self.rights.rights_of(institution_id, actor_id)
        units = rights.units_for(P.RECORDS_MATRICULATE)
        ensure_may(units is None or units)
        return rights

    def places(self, institution_id, rights):
        open_years = self.access.open_year_ids(institution_id, self.now().date())
        found = []
        for x in self.access.active_cohorts(institution_id):
            if not rights.allows_for(P.RECORDS_MATRICULATE, x.program_unit_id):
                continue
            plan = self.academic.cohort_curriculum_id(institution_id, x.id)
            refusal = ('promotion_year_closed' if x.academic_period_id not in open_years
                       else None if plan else 'promotion_without_programme')
            found.append(Place(x.id, x.name, x.level, x.program_unit_id, x.academic_period_id, plan, refusal))
        return tuple(found)

    def read(self, actor_id, institution_id, name, content, cohort_id):
        rights = self.ensure_may_enrol(actor_id, institution_id)
        listed = read_list(self.files.rows(name, content), self.now().date())
        return judge(listed, self.places(institution_id, rights), cohort_id,
                     self.repo.list_by_institution(institution_id))


class StudentListQueries:
    def __init__(self, reader: StudentListReader):
        self.reader = reader

    def template(self, actor_id, institution_id):
        self.reader.ensure_may_enrol(actor_id, institution_id)
        return self.reader.files.template()

    def check(self, actor_id, institution_id, name, content, cohort_id=None):
        listed = self.reader.read(actor_id, institution_id, name, content, cohort_id)
        return listed, signature(listed)


class StudentListCommands:
    def __init__(self, reader: StudentListReader, records, accounts: StudentAccounts, unit_of_work):
        self.reader = reader
        self.records = records
        self.accounts = accounts
        self.unit_of_work = unit_of_work

    @transactional
    def enrol(self, actor_id, institution_id, name, content, cohort_id, agreed, leave_out_wrong=False):
        """`agreed` is the signature of the check: what was seen is what is written."""
        self.reader.ensure_may_enrol(actor_id, institution_id)
        self.records.repo.one_list_at_a_time(institution_id)
        listed = self.reader.read(actor_id, institution_id, name, content, cohort_id)
        ensure_agreed(signature(listed), agreed)
        return tuple(self.records.enrol_listed(
            actor_id, institution_id, line.place, line.person,
            self.accounts.open_account(f'{line.person.given_names} {line.person.family_name}'))
            for line in people_to_enrol(listed, leave_out_wrong))


class StudentAccessCommands:
    """The codes students use to take possession of the account opened for them."""

    def __init__(self, repo, access, rights, accounts: StudentAccounts, unit_of_work, audit=None):
        self.repo = repo
        self.access = access
        self.rights = rights
        self.accounts = accounts
        self.unit_of_work = unit_of_work
        self.audit = audit

    def _codes(self, actor_id, institution_id, students):
        institution = self.access.institution_name(institution_id)
        issued = []
        for s in students:
            code = self.accounts.issue_code(s.account_id, institution)
            if code:
                issued.append((s, code))
                if self.audit:
                    self.audit.write(actor_id=actor_id, action='student.access_code.issued', entity_type='student_record',
                                     entity_id=s.id, metadata={'institution_id': institution_id})
        ensure_someone_waits(issued)
        return institution, tuple(issued)

    def _ensure_may(self, actor_id, institution_id, unit_id):
        ensure_member(self.access.active_member(institution_id, actor_id))
        ensure_may(self.rights.rights_of(institution_id, actor_id).allows_for(P.RECORDS_MATRICULATE, unit_id))

    @transactional
    def for_cohort(self, actor_id, institution_id, cohort_id):
        cohort = self.access.cohort(institution_id, cohort_id)
        self._ensure_may(actor_id, institution_id, cohort.program_unit_id if cohort else None)
        return self._codes(actor_id, institution_id, [
            s for s in self.repo.list_by_institution(institution_id) if s.cohort_id == cohort_id and s.is_active])

    @transactional
    def for_student(self, actor_id, institution_id, student_id):
        student = self.repo.get(student_id)
        mine = student if student and student.institution_id == institution_id else None
        self._ensure_may(actor_id, institution_id, mine.program_unit_id if mine else None)
        ensure_record_found(mine)
        return self._codes(actor_id, institution_id, [mine])
