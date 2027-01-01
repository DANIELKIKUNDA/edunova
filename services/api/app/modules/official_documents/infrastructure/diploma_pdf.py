"""The diploma as it is printed: one landscape A4 page, ready to be signed and sealed."""
from datetime import date
from io import BytesIO

import fitz
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

WIDTH, HEIGHT = landscape(A4)
INK, SOFT, LINE = HexColor('#10203F'), HexColor('#4A5670'), HexColor('#B08D3C')
SERIF, BOLD, ITALIC = 'Times-Roman', 'Times-Bold', 'Times-Italic'
MONTHS = ('janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre',
          'décembre')


def in_words(day):
    return f"{'1er' if day.day == 1 else day.day} {MONTHS[day.month - 1]} {day.year}"


def _born(value):
    try:
        return in_words(date.fromisoformat(value)) if value else None
    except ValueError:
        return value


def _centred(page, text, y, font, size, colour=INK, room=WIDTH - 190, lines=2):
    """Long names and titles shrink, then wrap: nothing is ever cut."""
    while len(simpleSplit(text, font, size, room)) > lines or any(
            stringWidth(w, font, size) > room for w in text.split()):
        size -= 1
    page.setFillColor(colour)
    page.setFont(font, size)
    for line in simpleSplit(text, font, size, room):
        page.drawCentredString(WIDTH / 2, y, line)
        y -= size * 1.15
    return y


def render_diploma(text) -> bytes:
    output = BytesIO()
    page = Canvas(output, pagesize=(WIDTH, HEIGHT))
    page.setTitle(f'Diplôme {text.register_number}')
    page.setStrokeColor(LINE)
    for inset, width in ((24, 2.2), (31, 0.6)):
        page.setLineWidth(width)
        page.rect(inset, inset, WIDTH - 2 * inset, HEIGHT - 2 * inset)
    y = _centred(page, text.institution, HEIGHT - 84, BOLD, 23)
    y = _centred(page, 'DIPLÔME', min(y - 22, HEIGHT - 148), BOLD, 38, LINE, lines=1)
    y = _centred(page, 'Vu les décisions officielles des jurys et l’inscription au registre, il est conféré à', y - 2, ITALIC, 14, SOFT)
    y = _centred(page, text.holder, y - 20, BOLD, 29)
    born = _born(text.birth_date)
    y = _centred(page, ' · '.join(filter(None, (born and f'né(e) le {born}', f'matricule {text.matricule}'))), y + 4, SERIF, 12.5, SOFT)
    y = _centred(page, 'le grade de', y - 10, ITALIC, 14, SOFT)
    y = _centred(page, text.title, y - 16, BOLD, 25)
    if text.honour:
        y = _centred(page, f'avec la mention « {text.honour} »', y - 1, SERIF, 15)
    _centred(page, f'Conféré le {in_words(text.conferred_on)}, registre nº {text.register_number}', y - 5, SERIF, 13)
    for x, who in ((70, 'Le chef d’établissement'), (WIDTH / 2 - 85, 'Le secrétaire académique')):
        page.setStrokeColor(SOFT)
        page.setLineWidth(0.6)
        page.line(x, 72, x + 170, 72)
        page.setFillColor(SOFT)
        page.setFont(SERIF, 11)
        page.drawCentredString(x + 85, 58, who)
    code = qr.QrCodeWidget(text.verification)
    left, bottom, right, top = code.getBounds()
    square = Drawing(62, 62, transform=[62 / (right - left), 0, 0, 62 / (top - bottom), 0, 0])
    square.add(code)
    renderPDF.draw(square, page, WIDTH - 130, 62)
    page.setFont(SERIF, 7.5)
    page.drawCentredString(WIDTH - 99, 52, text.serial_number)
    page.showPage()
    page.save()
    return output.getvalue()


def bind_pages(pdfs) -> bytes:
    book = fitz.open()
    for pdf in pdfs:
        with fitz.open(stream=pdf, filetype='pdf') as part:
            book.insert_pdf(part)
    return book.tobytes(deflate=True)
