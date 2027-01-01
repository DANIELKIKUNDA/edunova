"""The list as a file: Excel or CSV in, a template and printed access slips out."""
from __future__ import annotations

import csv
from io import BytesIO, StringIO
from xml.sax.saxutils import escape
from zipfile import ZipFile

import defusedxml.ElementTree  # noqa: F401 (openpyxl then refuses hostile XML)
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from app.modules.student_records.domain.student_lists import MAX_BYTES, empty, not_supported, too_big

MAX_UNPACKED = 60 * 1024 * 1024
MAX_ROWS, MAX_COLUMNS = 1100, 60  # a little more than a list may hold: the domain says it is too long
HEADINGS = ('Nom', 'Postnom', 'Prénom', 'Matricule', 'Date de naissance', 'Téléphone', 'E-mail', 'Promotion')


class SpreadsheetFiles:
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

    def template(self):
        book = Workbook()
        sheet = book.active
        sheet.title = 'Étudiants'
        sheet.append(HEADINGS)
        for cell, width in zip(sheet[1], (20, 20, 20, 22, 20, 20, 30, 28), strict=True):
            cell.font, cell.fill = Font(bold=True), PatternFill('solid', fgColor='E8EDF5')
            sheet.column_dimensions[cell.column_letter].width = width
        for column in 'DF':  # a phone or a matricule keeps its zeros
            for row in range(2, 1002):
                sheet[f'{column}{row}'].number_format = '@'
        for row in range(2, 1002):
            sheet[f'E{row}'].number_format = 'dd/mm/yyyy'
        sheet.freeze_panes = 'A2'
        help_sheet = book.create_sheet('Mode d’emploi')
        for line in ('Une ligne par étudiant. Seuls le nom et le prénom (ou le postnom) sont obligatoires.',
                     'Matricule : laissez vide pour qu’EduNova en donne un.',
                     'Date de naissance : jour/mois/année, par exemple 25/03/2005.',
                     'Promotion : facultative si vous choisissez la promotion à l’écran.',
                     'Renvoyer la même liste ne crée pas de doublon : les étudiants déjà inscrits sont laissés tels quels.'):
            help_sheet.append((line,))
        help_sheet.column_dimensions['A'].width = 100
        output = BytesIO()
        book.save(output)
        return output.getvalue()


def _readable(code):
    return '-'.join(code[i:i + 4] for i in range(0, len(code), 4))


def render_access_slips(institution, issued, until):
    """One slip per student, to cut out and hand over."""
    body = ParagraphStyle('slip', fontName='Helvetica', fontSize=9, leading=12)
    code = ParagraphStyle('code', parent=body, fontName='Courier-Bold', fontSize=14, leading=20)
    slips = [[Paragraph(f'<b>{escape(institution)}</b>', body),
              Paragraph(f'<b>{escape(s.family_name)} {escape(s.given_names)}</b><br/>Matricule : {escape(s.matricule)}', body),
              Paragraph(_readable(key), code),
              Paragraph('Dans EduNova, touchez « J’ai un code d’étudiant », écrivez ce code, puis choisissez votre '
                        f'mot de passe. Valable jusqu’au {until:%d/%m/%Y}. Ce code est personnel.', body)]
             for s, key in issued]
    slips += [''] * (len(slips) % 2)
    table = Table([slips[i:i + 2] for i in range(0, len(slips), 2)], colWidths=[270, 270])
    table.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), .5, colors.grey, None, (3, 3)), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 12), ('RIGHTPADDING', (0, 0), (-1, -1), 12),
        ('TOPPADDING', (0, 0), (-1, -1), 10), ('BOTTOMPADDING', (0, 0), (-1, -1), 12)]))
    output = BytesIO()
    SimpleDocTemplate(output, title='Codes d’accès', pagesize=A4, leftMargin=27, rightMargin=27, topMargin=28,
                      bottomMargin=28).build([table])
    return output.getvalue()
