"""What every list kept in a spreadsheet has in common: titles, cells, and who a line is about."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime

MAX_BYTES = 5 * 1024 * 1024
MAX_LINES = 1000
HEADER_WITHIN = 15  # schools write their name and the year above the table

WHO = {
    'family_name': ('nom', 'nom de famille', 'name', 'last name', 'surname', 'family name'),
    'middle_name': ('postnom', 'post nom', 'postnoms', 'middle name'),
    'given_names': ('prenom', 'prenoms', 'first name', 'given name', 'given names', 'prenoms et postnom',
                    'postnom et prenom', 'postnom et prenoms', 'postnom prenom'),
    'full_name': ('nom complet', 'noms', 'nom et prenom', 'noms et prenoms', 'nom et prenoms', 'nom postnom et prenom',
                  'nom postnom prenom', 'noms et postnoms', 'noms postnoms et prenoms', 'nom et postnom',
                  'full name', 'etudiant', 'nom de l etudiant'),
    'matricule': ('matricule', 'numero matricule', 'numero de matricule', 'n matricule', 'student id',
                  'student number', 'code etudiant', 'numero etudiant'),
}
LINE_NUMBERS = {'', 'n', 'no', 'nr', 'numero', 'n ordre', 'numero d ordre'}


def titles_of(fields) -> dict[str, str]:
    return {title: field for field, titles in fields.items() for title in titles}


def plain(text) -> str:
    """« Né(e) le » and « NE E LE » are the same title."""
    letters = unicodedata.normalize('NFKD', str(text)).encode('ascii', 'ignore').decode().lower()
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', letters).split())


def cell_text(cell) -> str:
    if cell is None or isinstance(cell, bool):
        return ''
    if isinstance(cell, float) and cell.is_integer():
        cell = int(cell)  # Excel keeps a phone or a matricule as 970123456.0
    if isinstance(cell, datetime):
        cell = cell.date().isoformat()
    return ' '.join(str(cell).replace('\x00', '').split())


def name_key(*names) -> tuple[str, ...]:
    """The order of the names differs from one list to the next."""
    return tuple(sorted(plain(' '.join(names)).split()))


def not_supported():
    return ValueError('spreadsheet_not_supported')


def too_big():
    return ValueError('spreadsheet_too_big')


def empty():
    return ValueError('spreadsheet_empty')
