"""SQLite forgives what PostgreSQL refuses: these two mistakes once reached the real database."""
import ast
import re
from enum import Enum
from pathlib import Path

import app.runtime  # noqa: F401 (maps every table)
from app.modules.campus.domain.invitations import InvitationState
from app.modules.applications.domain.model import DocumentState
from app.modules.official_documents.domain.model import DocumentState as OfficialState
from app.modules.service_desk.domain.model import RequestKind
from app.modules.student_records.domain.model import RegistrationState, StudentState
from app.shared.infrastructure.database import Base

ROOT = Path(__file__).resolve().parents[1]
ROWS = {m.class_.__name__: m.local_table for m in Base.registry.mappers}


def allowed_values():
    found = {}
    for file in sorted((ROOT / 'migrations').glob('*.sql')):
        sql = file.read_text(encoding='utf-8')
        for table, body in re.findall(r'(?:CREATE TABLE(?: IF NOT EXISTS)?|ALTER TABLE) (\w+)(.*?);', sql, re.S | re.I):
            for column, values in re.findall(r"CHECK\s*\(\s*(\w+)\s+IN\s*\(([^)]*)\)", body, re.I):
                found[table, column] = set(re.findall(r"'([^']*)'", values))
    return found


def test_the_database_accepts_every_value_the_domain_writes():
    allowed = allowed_values()
    written: dict[tuple[str, str], type[Enum]] = {
        ('student_service_requests', 'kind'): RequestKind,
        ('candidate_application_documents', 'state'): DocumentState,
        ('official_documents', 'state'): OfficialState,
        ('campus_invitations', 'state'): InvitationState,
        ('student_records', 'state'): StudentState,
        ('student_academic_registrations', 'state'): RegistrationState,
    }
    for column, values in written.items():
        if column in allowed:
            assert {v.value for v in values} <= allowed[column], column


def test_a_row_is_sent_before_the_rows_that_refer_to_it():
    """Without a declared relationship the order of inserts is not guaranteed: flush in between."""
    parents = {name: {key.target_fullname.split('.')[0] for column in table.columns for key in column.foreign_keys}
               for name, table in ROWS.items()}
    wrong = []
    for file in (ROOT / 'app').rglob('*.py'):
        source = file.read_text(encoding='utf-8')
        for function in ast.walk(ast.parse(source)):
            if isinstance(function, ast.FunctionDef):
                body = ast.get_source_segment(source, function)
                made = [n for n in ROWS if re.search(rf'\b{n}\(', body)]
                if 'flush(' not in body and any(ROWS[p].name in parents[c] for c in made for p in made if p != c):
                    wrong.append(f'{file.name}:{function.name}')
    assert not wrong


def test_every_moment_keeps_its_time_zone():
    """A moment without a zone is shown as local time: the cashier read two hours too early."""
    bare, zoned = set(), set()
    for file in sorted((ROOT / 'migrations').glob('*.sql')):
        sql = re.sub(r'--.*', '', file.read_text(encoding='utf-8'))
        for table, body in re.findall(r'(?:CREATE TABLE(?: IF NOT EXISTS)?|ALTER TABLE) (\w+)(.*?);', sql, re.S | re.I):
            bare |= {(table, c) for c in re.findall(
                r'(\w+)\s+TIMESTAMP\b(?!\s+WITH TIME ZONE)', body, re.I)}
            zoned |= {(table, c) for c in re.findall(r'ALTER COLUMN (\w+) TYPE TIMESTAMPTZ', body, re.I)}
    assert bare <= zoned, bare - zoned
