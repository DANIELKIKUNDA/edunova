"""Marks kept in a spreadsheet: read, compared with the gradebook, then recorded once agreed.

An empty cell says nothing: it never erases a mark. An excuse needs a written reason, so it is
given on screen; a list may only repeat one that is already there.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, replace
from enum import StrEnum

from app.modules.gradebook.domain.model import AttendanceOutcome, MarkState
from app.shared.domain.spreadsheets import (
    HEADER_WITHIN, LINE_NUMBERS, MAX_LINES, WHO, cell_text, empty, name_key, plain, titles_of)

_WHO = titles_of(WHO)
_ANY_MARK = {'cote', 'cotes', 'note', 'notes', 'points', 'resultat', 'score', 'mark', 'grade'}
_ABSENT = {'abs', 'absent', 'absente'}
_EXCUSED = {'aj': AttendanceOutcome.JUSTIFIED_ABSENCE, 'absence justifiee': AttendanceOutcome.JUSTIFIED_ABSENCE,
            'justifie': AttendanceOutcome.JUSTIFIED_ABSENCE, 'justifiee': AttendanceOutcome.JUSTIFIED_ABSENCE,
            'ex': AttendanceOutcome.EXEMPT, 'exempt': AttendanceOutcome.EXEMPT, 'dispense': AttendanceOutcome.EXEMPT,
            'dispensee': AttendanceOutcome.EXEMPT}
_WRITTEN = {AttendanceOutcome.ABSENT: 'ABS', AttendanceOutcome.JUSTIFIED_ABSENCE: 'AJ', AttendanceOutcome.EXEMPT: 'EX'}
_SCALE = re.compile(r'^(.*?)[\s(\[]*(?:/|\bsur\b)\s*(\d+(?:[.,]\d+)?)\s*[)\]]?\s*$', re.IGNORECASE)


class EntryState(StrEnum):
    NEW = 'new'
    CHANGED = 'changed'
    SAME = 'same'
    TO_CORRECT = 'to_correct'


@dataclass(frozen=True, slots=True)
class ListedStudent:
    id: str
    matricule: str | None
    name: str
    expected: bool = True  # False when the course is already earned


@dataclass(frozen=True, slots=True)
class Entry:
    """One cell of the list; without a component, a whole line that cannot be read."""
    number: int  # as the spreadsheet shows it
    name: str
    matricule: str | None
    student_id: str | None = None
    component_id: str | None = None
    component: str | None = None
    attendance: AttendanceOutcome = AttendanceOutcome.PRESENT
    score: float | None = None
    before: str | None = None  # what the gradebook says today
    lowered: bool = False
    note: str | None = None
    version: int | None = None
    state: EntryState = EntryState.NEW
    problem: str | None = None

    def wrong(self, problem):
        return replace(self, state=EntryState.TO_CORRECT, problem=problem)

    @property
    def writes(self):
        return self.state in {EntryState.NEW, EntryState.CHANGED}

    @property
    def written(self):
        return written(self.attendance, self.score)


@dataclass(frozen=True, slots=True)
class MarksList:
    entries: tuple[Entry, ...]
    components: tuple[str, ...]  # titles found in the list
    unused: tuple[str, ...]
    without_mark: tuple[str, ...]  # names of those who would still miss a mark

    def in_state(self, state):
        return tuple(x for x in self.entries if x.state == state)

    @property
    def outcome(self):
        """What the person who checks is shown: the basis of their agreement."""
        return '\n'.join(f'{x.number}|{x.student_id}|{x.component_id}|{x.state.value}|{x.written}|{x.before}|{x.version}'
                         f'|{x.problem}' for x in self.entries)


def written(attendance, score) -> str | None:
    """As people write it in a list: 14, 12.5, ABS, AJ, EX."""
    if attendance != AttendanceOutcome.PRESENT:
        return _WRITTEN[attendance]
    return None if score is None else f'{score:.10g}'


def column_title(component) -> str:
    return f'{component.title} /{component.max_score:g}'


def sheet_rows(components, students, marks):
    """The gradebook as a list to fill and send back."""
    known = {(m.student_account_id, m.component_id): m for m in marks}

    def cell(student, component):
        mark = known.get((student.id, component.id))
        if not mark:
            return None
        return mark.score if mark.attendance == AttendanceOutcome.PRESENT else _WRITTEN[mark.attendance]
    return [(s.matricule, s.name, *(cell(s, c) for c in components)) for s in sorted(students, key=lambda s: plain(s.name)) if s.expected]


def _component_of(title, components, chosen):
    """The evaluation a column is about. « Examen /10 » never fills an exam marked out of 20."""
    bare, scale = title, None
    found = [c for c in components if plain(c.title) == plain(title)]
    announced = _SCALE.match(title)
    if not found and announced:
        bare, scale = announced[1], float(announced[2].replace(',', '.'))
        found = [c for c in components if plain(c.title) == plain(bare)]
    if chosen and plain(bare) in _ANY_MARK:
        found = [chosen]
    if chosen:
        found = [c for c in found if c.id == chosen.id]
    if len(found) > 1:
        raise ValueError('marks_list_titles_repeat')
    if found and scale is not None and not math.isclose(scale, found[0].max_score):
        raise ValueError('marks_list_scale_differs')
    return found[0] if found else None


def _header(rows, components, chosen):
    for index, row in enumerate(rows[:HEADER_WITHIN]):
        titles = [cell_text(cell) for cell in row]
        who = {}
        for column, title in enumerate(titles):
            field = _WHO.get(plain(title))
            if field:
                if field in who:
                    raise ValueError('marks_list_column_twice')
                who[field] = column
        if not {'matricule', 'family_name', 'full_name'} & who.keys():
            continue
        marks = {column: found for column, title in enumerate(titles)
                 if title and column not in who.values() and (found := _component_of(title, components, chosen))}
        if not marks:
            raise ValueError('marks_list_marks_missing')
        if len({c.id for c in marks.values()}) < len(marks):
            raise ValueError('marks_list_column_twice')
        unused = tuple(title for column, title in enumerate(titles)
                       if column not in marks and column not in who.values() and plain(title) not in LINE_NUMBERS)
        return index, who, marks, unused
    raise ValueError('marks_list_students_missing')


def _mark(cell, maximum):
    """(attendance, score, problem), or None when the cell says nothing."""
    text = cell_text(cell)
    word = plain(text)
    if not text or text in {'-', '–', '—'}:
        return None
    if word in _ABSENT:
        return AttendanceOutcome.ABSENT, None, None
    if word in _EXCUSED:
        return _EXCUSED[word], None, None
    parts = re.fullmatch(r'([+-]?\d+(?:[.,]\d+)?)(?:\s*/\s*(\d+(?:[.,]\d+)?))?', text)
    if not isinstance(cell, (int, float, str)) or not parts:  # Excel may have turned 12.5 into a date
        return AttendanceOutcome.PRESENT, None, 'mark_unreadable'
    score = float(cell) if isinstance(cell, (int, float)) else float(parts[1].replace(',', '.'))
    if parts[2] and not math.isclose(float(parts[2].replace(',', '.')), maximum):
        return AttendanceOutcome.PRESENT, None, 'mark_out_of_scale'
    if not 0 <= score <= maximum:
        return AttendanceOutcome.PRESENT, score, 'mark_out_of_scale'
    return AttendanceOutcome.PRESENT, score, None


def _who(name, matricule, students, by_matricule, by_name):
    """A matricule decides; the name only confirms it. Without one, the name must be unique."""
    if matricule:
        student = by_matricule.get(matricule.casefold())
        if not student:
            return None, 'student_unknown'
        if name and not set(name_key(name)) & set(name_key(student.name)):
            return None, 'student_name_differs'
        return student, None
    found = by_name.get(name_key(name), ())
    return (found[0], None) if len(found) == 1 else (None, 'student_ambiguous' if found else 'student_unknown')


def _against(entry, mark):
    """New, changed, or already what the gradebook says."""
    excused = entry.attendance in _EXCUSED.values()
    if not mark:
        return entry.wrong('excuse_on_screen') if excused else entry
    before = written(mark.attendance, mark.score)
    entry = replace(entry, before=before, version=mark.row_version,
                    note=mark.note if mark.attendance == entry.attendance else None)
    if before == entry.written:
        # A draft repeated by the list is a mark to record: a list holds final marks.
        return entry if mark.state == MarkState.DRAFT and not excused else replace(entry, state=EntryState.SAME)
    if excused:
        return entry.wrong('excuse_on_screen')
    return replace(entry, state=EntryState.CHANGED, lowered=(entry.score or 0) < (mark.score or 0))


def read_marks(rows, components, students, marks, chosen_id=None) -> MarksList:
    """`rows` are all the rows of the sheet, in order: the first is number 1."""
    chosen = next((c for c in components if c.id == chosen_id), None)
    if chosen_id and not chosen:
        raise ValueError('marks_list_component_not_found')
    header, who, columns, unused = _header(rows, components, chosen)
    by_matricule = {s.matricule.casefold(): s for s in students if s.matricule}
    by_name = {}
    for s in students:
        by_name.setdefault(name_key(s.name), []).append(s)
    known = {(m.student_account_id, m.component_id): m for m in marks}
    found = []
    for number, row in enumerate(rows[header + 1:], header + 2):
        cell = lambda column: row[column] if column is not None and column < len(row) else None
        matricule = cell_text(cell(who.get('matricule')))
        name = ' '.join(x for x in (cell_text(cell(who.get(f))) for f in WHO if f != 'matricule') if x)
        given = {column: mark for column, c in columns.items() if (mark := _mark(cell(column), c.max_score))}
        if (matricule or name) and given:  # a total or an average under the table belongs to nobody
            found.append((number, name, matricule, given, *_who(name, matricule, students, by_matricule, by_name)))
    if not found:
        raise empty()
    if len(found) > MAX_LINES:
        raise ValueError('marks_list_too_long')
    times = Counter(student.id for *_, student, _ in found if student)
    entries = []
    for number, name, matricule, given, student, problem in found:
        line = Entry(number, name or student.name, matricule or None)
        if student and times[student.id] > 1:
            problem = 'student_twice'
        if problem:
            entries.append(line.wrong(problem))
            continue
        line = replace(line, student_id=student.id, name=student.name, matricule=student.matricule)
        for column, (attendance, score, unreadable) in given.items():
            c = columns[column]
            entry = replace(line, component_id=c.id, component=c.title, attendance=attendance, score=score)
            entries.append(entry.wrong(unreadable) if unreadable else _against(entry, known.get((student.id, c.id))))
    filled = {(x.student_id, x.component_id) for x in entries if x.state != EntryState.TO_CORRECT} | known.keys()
    used = tuple(columns.values())
    return MarksList(tuple(entries), tuple(c.title for c in used), unused, tuple(
        s.name for s in sorted(students, key=lambda s: plain(s.name)) 
        if s.expected and any((s.id, c.id) not in filled for c in used)))


def refuse_students(listed: MarksList, refused_ids) -> MarksList:
    """Those the course itself does not expect: exempted, suspended, gone."""
    return replace(listed, entries=tuple(
        x.wrong('student_not_eligible') if x.writes and x.student_id in refused_ids else x for x in listed.entries))


def ensure_agreed(checked, agreed):
    """The list, the gradebook or the students changed since the check: look again first."""
    if checked != agreed:
        raise ValueError('marks_list_changed')


def marks_to_record(listed: MarksList, leave_out_wrong):
    if listed.in_state(EntryState.TO_CORRECT) and not leave_out_wrong:
        raise ValueError('marks_list_to_correct')
    wanted = tuple(x for x in listed.entries if x.writes)
    if not wanted:
        raise ValueError('marks_list_nothing_new')
    return wanted
