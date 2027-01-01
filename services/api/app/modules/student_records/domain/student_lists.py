"""Reading the list an institution already keeps, and saying what would happen to each line.

Nothing here knows about Excel: a list is rows of cells. A line is either new, already enrolled,
or to correct; a student already enrolled is never changed by a list.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, datetime
from enum import StrEnum

from app.modules.student_records.domain.cycles import is_former
from app.shared.domain.spreadsheets import (
    HEADER_WITHIN, LINE_NUMBERS, MAX_LINES, WHO, cell_text, empty, name_key, plain, titles_of)

_AGES = (12, 90)

FIELDS = {
    **WHO,
    'birth_date': ('date de naissance', 'naissance', 'ne le', 'ne e le', 'birth date', 'birthdate', 'date of birth', 'dob'),
    'phone_number': ('telephone', 'tel', 'numero de telephone', 'numero telephone', 'gsm', 'phone', 'phone number',
                     'mobile', 'whatsapp', 'portable'),
    'email': ('email', 'e mail', 'mail', 'adresse email', 'adresse e mail', 'courriel', 'email address'),
    'cohort': ('promotion', 'classe', 'cohorte', 'auditoire', 'cohort', 'class'),
}
_BY_TITLE = titles_of(FIELDS)


class LineState(StrEnum):
    NEW = 'new'
    KNOWN = 'known'
    TO_CORRECT = 'to_correct'


@dataclass(frozen=True, slots=True)
class Place:
    """A promotion, and why nobody can enter it through a list when that is so."""
    id: str
    name: str
    level: str
    program_unit_id: str
    academic_year_id: str
    curriculum_id: str | None
    refusal: str | None = None


@dataclass(frozen=True, slots=True)
class Person:
    family_name: str
    given_names: str
    matricule: str | None = None
    birth_date: str | None = None
    phone_number: str | None = None
    email: str | None = None


@dataclass(frozen=True, slots=True)
class Line:
    number: int  # as the spreadsheet shows it
    person: Person
    cohort: str | None = None
    place: Place | None = None
    state: LineState = LineState.NEW
    problems: tuple[str, ...] = ()
    matricule: str | None = None  # of the student already enrolled

    def wrong(self, *problems):
        return replace(self, state=LineState.TO_CORRECT, problems=self.problems + problems) if problems else self


@dataclass(frozen=True, slots=True)
class StudentList:
    lines: tuple[Line, ...]
    columns: tuple[tuple[str, str], ...]  # title in the file, what it was understood as
    unused: tuple[str, ...]

    def in_state(self, state):
        return tuple(line for line in self.lines if line.state == state)

    @property
    def outcome(self):
        """What the person who checks is shown, line by line: the basis of their agreement."""
        return '\n'.join(f'{x.number}|{x.state.value}|{x.place.id if x.place else ""}|{x.person}' for x in self.lines)


def _header(rows):
    for index, row in enumerate(rows[:HEADER_WITHIN]):
        found = {}
        for column, cell in enumerate(row):
            field = _BY_TITLE.get(plain(cell_text(cell)))
            if field:
                if field in found:
                    raise ValueError('student_list_column_twice')
                found[field] = column
        if {'family_name', 'full_name'} & found.keys():
            if not {'given_names', 'middle_name', 'full_name'} & found.keys():
                found['full_name'] = found.pop('family_name')  # one column « Nom » holds the whole name
            return index, found
    raise ValueError('student_list_names_missing')


def _birth_date(cell, today):
    if isinstance(cell, datetime):
        value = cell.date()
    elif isinstance(cell, date):
        value = cell
    else:
        text = cell_text(cell)
        if not text:
            return None, ()
        value = None
        for shape in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%d.%m.%Y'):
            try:
                value = datetime.strptime(text, shape).date()
                break
            except ValueError:
                continue
    if value is None or not _AGES[0] <= (today - value).days / 365.25 <= _AGES[1]:
        return None, ('birth_date_invalid',)
    return value.isoformat(), ()


def _line(number, cells, today):
    wrong = []
    family, given = cells['family_name'], ' '.join(x for x in (cells['middle_name'], cells['given_names']) if x)
    if cells['full_name'] and not family:
        family, _, given = cells['full_name'].partition(' ')
    if not family or not given:
        wrong.append('name_incomplete')
    if len(family) > 120 or len(given) > 160:
        wrong.append('name_too_long')
    birth, late = _birth_date(cells['raw_birth_date'], today)
    wrong += late
    phone, email, matricule = cells['phone_number'], cells['email'].lower(), cells['matricule']
    if phone and not re.fullmatch(r'\+?\d{8,15}', re.sub(r'[\s().\-]', '', phone)):
        wrong.append('phone_invalid')
    if email and (len(email) > 254 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email)):
        wrong.append('email_invalid')
    if len(matricule) > 80:
        wrong.append('matricule_too_long')
    person = Person(family[:120], given[:160], matricule[:80] or None, birth, phone[:40] or None, email or None)
    return Line(number, person, cells['cohort'] or None).wrong(*wrong)


def read_list(rows, today) -> StudentList:
    """`rows` are all the rows of the sheet, in order: the first is number 1."""
    header, columns = _header(rows)
    titles = {column: cell_text(cell) for column, cell in enumerate(rows[header])}
    lines = []
    for index, row in enumerate(rows[header + 1:], header + 2):
        cell = lambda field: row[columns[field]] if field in columns and columns[field] < len(row) else None
        cells = {field: cell_text(cell(field)) for field in FIELDS}
        if not any(cells.values()):
            continue
        lines.append(_line(index, {**cells, 'raw_birth_date': cell('birth_date')}, today))
    if not lines:
        raise empty()
    if len(lines) > MAX_LINES:
        raise ValueError('student_list_too_long')
    used = set(columns.values())
    return StudentList(tuple(lines), tuple((titles[column], field) for field, column in columns.items()),
                       tuple(title for column, title in titles.items()
                             if column not in used and plain(title) not in LINE_NUMBERS))


def _place(line, places, chosen):
    if not line.cohort:
        return (chosen, chosen.refusal) if chosen else (None, 'promotion_missing')
    wanted = plain(line.cohort)
    for spelling in ('name', 'level'):  # its full name first: several promotions share a level
        found = [p for p in places if plain(getattr(p, spelling)) == wanted]
        usable = [p for p in found if not p.refusal]
        if len(usable) == 1:
            return usable[0], None
        if len(usable) > 1:
            return None, 'promotion_ambiguous'
        if found:
            return found[0], found[0].refusal
    return None, 'promotion_unknown'


def _name(person):
    return name_key(person.family_name, person.given_names)


def _same_birth(one, other):
    return not one.birth_date or not other.birth_date or one.birth_date == other.birth_date


def _against_students(line, by_matricule, by_place, former):
    """Already enrolled, new, or too close to somebody else to decide alone."""
    person = line.person
    holder = by_matricule.get(person.matricule.casefold()) if person.matricule else None
    if holder:
        if _name(holder) == _name(person):
            if is_former(holder):
                return line.wrong('former_student')
            return replace(line, state=LineState.KNOWN, matricule=holder.matricule)
        return line.wrong('matricule_of_someone_else')
    if person.birth_date and (_name(person), person.birth_date) in former:
        return line.wrong('former_student')
    twin = next((s for s in by_place.get((line.place.id, _name(person)), ()) if _same_birth(s, person)), None)
    if not twin:
        return line
    if person.matricule:
        return line.wrong('looks_enrolled')
    return replace(line, state=LineState.KNOWN, matricule=twin.matricule)


def judge(listed: StudentList, places, chosen_id, students) -> StudentList:
    """`students` are the records of the institution."""
    chosen = next((p for p in places if p.id == chosen_id), None)
    if chosen_id and not chosen:
        raise ValueError('student_list_promotion_not_found')
    by_matricule = {s.matricule.casefold(): s for s in students}
    by_place, former = {}, {(_name(s), s.birth_date) for s in students if s.birth_date and is_former(s)}
    for s in students:
        by_place.setdefault((s.cohort_id, _name(s)), []).append(s)
    placed = []
    for line in listed.lines:
        place, refusal = _place(line, places, chosen)
        placed.append(replace(line, place=place).wrong(*((refusal,) if refusal else ())))
    matricules = Counter(x.person.matricule.casefold() for x in placed if x.person.matricule)
    people = Counter((x.place.id, _name(x.person), x.person.birth_date) for x in placed if x.place)
    lines = []
    for line in placed:
        person = line.person
        if person.matricule and matricules[person.matricule.casefold()] > 1:
            line = line.wrong('matricule_twice')
        elif line.place and not person.matricule and people[line.place.id, _name(person), person.birth_date] > 1:
            line = line.wrong('person_twice')
        lines.append(line if line.problems else _against_students(line, by_matricule, by_place, former))
    return replace(listed, lines=tuple(lines))


def ensure_agreed(checked, agreed):
    """The list, the promotions or the students changed since the check: look again first."""
    if checked != agreed:
        raise ValueError('student_list_changed')


def people_to_enrol(listed: StudentList, leave_out_wrong):
    if listed.in_state(LineState.TO_CORRECT) and not leave_out_wrong:
        raise ValueError('student_list_to_correct')
    new = listed.in_state(LineState.NEW)
    if not new:
        raise ValueError('student_list_nobody_new')
    return new
