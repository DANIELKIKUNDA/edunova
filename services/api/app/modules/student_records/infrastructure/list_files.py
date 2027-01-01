"""The list as a file: a template to fill, and printed access slips."""
from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from app.shared.infrastructure.spreadsheets import SpreadsheetReader, new_sheet, saved

HEADINGS = ('Nom', 'Postnom', 'Prénom', 'Matricule', 'Date de naissance', 'Téléphone', 'E-mail', 'Promotion')


class SpreadsheetFiles(SpreadsheetReader):
    def template(self):
        book, sheet = new_sheet('Étudiants', HEADINGS, (20, 20, 20, 22, 20, 20, 30, 28))
        for column in 'DF':  # a phone or a matricule keeps its zeros
            for row in range(2, 1002):
                sheet[f'{column}{row}'].number_format = '@'
        for row in range(2, 1002):
            sheet[f'E{row}'].number_format = 'dd/mm/yyyy'
        help_sheet = book.create_sheet('Mode d’emploi')
        for line in ('Une ligne par étudiant. Seuls le nom et le prénom (ou le postnom) sont obligatoires.',
                     'Matricule : laissez vide pour qu’EduNova en donne un.',
                     'Date de naissance : jour/mois/année, par exemple 25/03/2005.',
                     'Promotion : facultative si vous choisissez la promotion à l’écran.',
                     'Renvoyer la même liste ne crée pas de doublon : les étudiants déjà inscrits sont laissés tels quels.'):
            help_sheet.append((line,))
        help_sheet.column_dimensions['A'].width = 100
        return saved(book)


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
