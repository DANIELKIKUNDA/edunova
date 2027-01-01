"""Excel and CSV files as rows of cells, and back. Nothing is ever executed or kept."""
from __future__ import annotations

import csv
from io import BytesIO, StringIO
from zipfile import ZipFile

import defusedxml.ElementTree  # noqa: F401 (openpyxl then refuses hostile XML)
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

from app.shared.domain.spreadsheets import MAX_BYTES, empty, not_supported, too_big

MAX_UNPACKED = 60 * 1024 * 1024
MAX_ROWS, MAX_COLUMNS = 1100, 60  # a little more than a list may hold: the domain says it is too long


def new_sheet(title, headings, widths):
    """A workbook ready to fill: bold titles that stay in view."""
    book = Workbook()
    sheet = book.active
    sheet.title = title
    add_row(sheet, headings)
    for cell, width in zip(sheet[1], widths, strict=True):
        cell.font, cell.fill = Font(bold=True), PatternFill('solid', fgColor='E8EDF5')
        sheet.column_dimensions[cell.column_letter].width = width
    sheet.freeze_panes = 'A2'
    return book, sheet


def add_row(sheet, values):
    """A name that starts with « = » stays a name, not a formula."""
    sheet.append(values)
    for cell in sheet[sheet.max_row]:
        if cell.data_type == 'f':
            cell.data_type = 's'


def saved(book) -> bytes:
    output = BytesIO()
    book.save(output)
    return output.getvalue()


class SpreadsheetReader:
    def rows(self, name, content):
        if not content:
            raise empty()
        if len(content) > MAX_BYTES:
            raise too_big()
        if content.startswith(b'PK'):
            return self._excel(content)
        if content.startswith(b'\xd0\xcf\x11\xe0') or not name.lower().endswith(('.csv', '.txt')):
            raise not_supported()  # the Excel format of before 2007
        return self._csv(content)

    def _excel(self, content):
        try:
            with ZipFile(BytesIO(content)) as archive:
                if sum(x.file_size for x in archive.infolist()) > MAX_UNPACKED:
                    raise too_big()
            book = load_workbook(BytesIO(content), read_only=True, data_only=True, keep_links=False)
        except ValueError:
            raise
        except Exception as error:  # a zip that is not a workbook, a protected or damaged one
            raise not_supported() from error
        try:
            for sheet in book.worksheets:  # the first sheet that holds something
                if sheet.sheet_state != 'visible':
                    continue
                sheet.reset_dimensions()  # some programs write a wrong size
                found = [tuple(row) for row in sheet.iter_rows(
                    max_row=MAX_ROWS, max_col=MAX_COLUMNS, values_only=True)]
                if any(cell is not None for row in found for cell in row):
                    return found
        finally:
            book.close()
        raise empty()

    def _csv(self, content):
        if b'\x00' in content:
            raise not_supported()
        try:
            text = content.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = content.decode('cp1252', 'replace')  # what Excel writes on a French Windows
        first = next((x for x in text.splitlines() if x.strip()), '')
        separator = max(';,\t', key=first.count)
        found = []
        try:
            for row in csv.reader(StringIO(text), delimiter=separator):
                found.append(tuple(row[:MAX_COLUMNS]))
                if len(found) == MAX_ROWS:
                    break
        except csv.Error as error:
            raise not_supported() from error
        return found
