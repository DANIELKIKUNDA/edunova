"""Filling a gradebook from the spreadsheet a teacher already keeps.

Checking writes nothing. Recording takes every agreed mark or none, and nothing twice:
the same list sent again finds its marks already there.
"""
from __future__ import annotations

from hashlib import sha256
from typing import Protocol

from app.modules.access_control.application.contracts import Permission as P
from app.modules.gradebook.domain.marks_lists import (
    ListedStudent, column_title, ensure_agreed, marks_to_record, read_marks, refuse_students, sheet_rows)
from app.shared.application.ports.unit_of_work import transactional


class MarksFiles(Protocol):
    def rows(self, name: str, content: bytes) -> list[tuple]: ...
    def sheet(self, headings, rows) -> bytes: ...


def signature(listed):
    return sha256(listed.outcome.encode()).hexdigest()


class MarksListReader:
    """What both sides see of a list, its gradebook and its students."""

    def __init__(self, repo, access, people, files: MarksFiles):
        self.repo = repo
        self.access = access
        self.people = people
        self.files = files

    def book(self, actor_id, institution_id, gradebook_id):
        """Filling a list is entering marks: the same permission, whatever the tool."""
        book = self.repo.gradebook(institution_id, gradebook_id)
        if not book:
            raise ValueError('gradebook_not_found')
        self.access.staff(actor_id, institution_id, book.offering_id, P.MARKS_ENTER)
        return book

    def students(self, institution_id, book):
        offering = self.access.teaching.offering(institution_id, book.offering_id)
        expected, found = set(self.access.students(institution_id, offering)), []
        for account_id in self.access.campus.cohort_student_ids(offering.cohort_id):
            person = self.people(institution_id, account_id)
            found.append(ListedStudent(account_id, person['matricule'], person['display_name'] or '',
                                       account_id in expected))
        return tuple(found)

    def read(self, actor_id, institution_id, gradebook_id, name, content, component_id):
        book = self.book(actor_id, institution_id, gradebook_id)
        book.ensure_marks_writable()
        listed = read_marks(self.files.rows(name, content), self.repo.components(book.id),
                            self.students(institution_id, book), self.repo.marks(book.id), component_id)
        writing = {x.student_id for x in listed.entries if x.writes}
        return book, refuse_students(listed, {
            s for s in writing if not self.access.expects(s, institution_id, book.offering_id)})


class MarksListQueries:
    def __init__(self, reader: MarksListReader):
        self.reader = reader

    def sheet(self, actor_id, institution_id, gradebook_id):
        """The gradebook as it is, ready to fill and send back."""
        book = self.reader.book(actor_id, institution_id, gradebook_id)
        components = self.reader.repo.components(book.id)
        return self.reader.files.sheet(
            ('Matricule', 'Nom complet', *map(column_title, components)),
            sheet_rows(components, self.reader.students(institution_id, book), self.reader.repo.marks(book.id)))

    def check(self, actor_id, institution_id, gradebook_id, name, content, component_id=None):
        _, listed = self.reader.read(actor_id, institution_id, gradebook_id, name, content, component_id)
        return listed, signature(listed)


class MarksListCommands:
    def __init__(self, reader: MarksListReader, gradebooks, unit_of_work):
        self.reader = reader
        self.gradebooks = gradebooks
        self.unit_of_work = unit_of_work

    @transactional
    def record(self, actor_id, institution_id, gradebook_id, name, content, component_id, agreed, leave_out_wrong=False):
        """`agreed` is the signature of the check: what was seen is what is written."""
        self.reader.repo.lock_gradebook(institution_id, gradebook_id)
        book, listed = self.reader.read(actor_id, institution_id, gradebook_id, name, content, component_id)
        ensure_agreed(signature(listed), agreed)
        return self.gradebooks.record_listed(
            actor_id, institution_id, book, marks_to_record(listed, leave_out_wrong), f'list:{agreed[:32]}')
