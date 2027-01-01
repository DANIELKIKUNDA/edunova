"""Printable deliberation grid and honours list. Values come from the server only."""
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

GRID_COLUMNS = 24
DECISIONS = {'pass': 'Réussite', 'carry': 'Admis avec dettes', 'retake': 'Rattrapage', 'deferred': 'Reporté'}


def _number(value):
    return '' if value is None else f'{value:.2f}'.rstrip('0').rstrip('.').replace('.', ',')


def _mark(value):
    return '-' if value is None else f'{value:.2f}'.replace('.', ',')


def _document(title, lines, tables, pagesize, legend=()):
    output = BytesIO()
    doc = SimpleDocTemplate(output, title=title, pagesize=pagesize, leftMargin=28, rightMargin=28,
                            topMargin=28, bottomMargin=36)
    styles = getSampleStyleSheet()
    story = [Paragraph(escape(title), styles['Title'])]
    story += [Paragraph(escape(line), styles['Normal']) for line in lines]
    for heading, table in tables:
        story += [Spacer(1, 12), *([Paragraph(escape(heading), styles['Heading2'])] if heading else []), table]
    story.append(Spacer(1, 12))
    story += [Paragraph(escape(line), styles['BodyText']) for line in legend]

    def footer(canvas, page):
        canvas.setFont('Helvetica', 8)
        canvas.drawRightString(page.pagesize[0] - 28, 18, f'Page {canvas.getPageNumber()}')

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()


def _table(rows, widths=None, size=9):
    table = Table(rows, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ('FONTSIZE', (0, 0), (-1, -1), size), ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e8edf5')), ('GRID', (0, 0), (-1, -1), .4, colors.grey),
        ('LEFTPADDING', (0, 0), (-1, -1), 3), ('RIGHTPADDING', (0, 0), (-1, -1), 3),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f7f9fc')])]))
    return table


def _heading(grid):
    state = {'draft': 'Document provisoire', 'locked': 'Délibération verrouillée', 'published': 'Résultats publiés'}
    lines = [grid['institution_name'], f"{grid['cohort_name']} - {grid['year_name']}",
            f"{grid['session'].name} - {state[grid['session'].state.value]}"]
    if grid['postponed']:
        lines += [f"Dossiers reportés, cotes manquantes : {', '.join(grid['postponed'])}",
                  f"Motif du report : {grid['session'].deferral_reason}"]
    return lines


def render_honours_list(grid):
    name = ParagraphStyle('name', fontSize=9, leading=11)
    rows = [['Rang', 'Matricule', 'Nom', 'Moyenne /20', 'Crédits', 'Décision', 'Mention']]
    for row in grid['students']:
        result = row['transcript']
        rows.append([row['rank'] or '-', row['matricule'], Paragraph(escape(row['name']), name), _mark(result.average),
                     f'{_number(result.earned)} / {_number(result.credits)}', DECISIONS[result.decision.value], Paragraph(escape(result.honour or '-'), name)])
    return _document('Palmarès', _heading(grid), [('', _table(rows, [34, 92, 150, 66, 60, 62, 74]))], A4)


def render_grid(grid):
    """One table per semester, then the synthesis the jury decides on."""
    text = ParagraphStyle('text', fontSize=7.5, leading=9)
    head = ParagraphStyle('head', fontSize=7, leading=8, fontName='Helvetica-Bold')
    width = landscape(A3)[0] - 56
    tables, legend = [], []
    for semester in grid['courses']:
        columns = []
        for unit, courses in semester['units']:
            columns += [('course', code, code) for code, _, _ in courses] + [('unit', unit, f'UE {unit}')]
            legend += [f'{code} : {title} ({_number(credits)} crédits, UE {unit})' for code, title, credits in courses]
        columns.append(('average', None, 'Moyenne'))
        for part in range(0, len(columns), GRID_COLUMNS):
            shown = columns[part:part + GRID_COLUMNS]
            rows = [[Paragraph(escape(t), head) for t in ('Matricule', 'Nom', *(label for _, _, label in shown))]]
            for row in grid['students']:
                values = _semester_values(row['transcript'], semester['semester'])
                rows.append([Paragraph(escape(row['matricule']), text), Paragraph(escape(row['name']), text),
                             *[values.get((kind, key), '-') for kind, key, _ in shown]])
            each = min(60, (width - 230) / len(shown))
            suffix = ' (suite)' if part else ''
            tables.append((f"Semestre {semester['semester']}{suffix}", _table(rows, [90, 140, *[each] * len(shown)], 7.5)))
    rows = [['Rang', 'Matricule', 'Nom', 'Moyenne /20', 'Crédits', 'Décision', 'Mention']]
    for row in grid['students']:
        result = row['transcript']
        rows.append([row['rank'] or '-', row['matricule'], Paragraph(escape(row['name']), text), _mark(result.average),
                     f'{_number(result.earned)} / {_number(result.credits)}', DECISIONS[result.decision.value], result.honour or '-'])
    tables.append(('Synthèse', _table(rows, [40, 110, 230, 80, 80, 90, 150])))
    return _document('Grille de délibération', _heading(grid), tables, landscape(A3),
                     ['* UE acquise par compensation.', *legend])


def _semester_values(transcript, number):
    values = {}
    for semester in transcript.semesters:
        if semester.semester != number:
            continue
        values['average', None] = _mark(semester.average)
        for unit in semester.units:
            values['unit', unit.code] = _mark(unit.average) + ('*' if unit.outcome == 'compensated' else '')
            values.update({('course', c.code): 'Disp.' if c.state == 'exempted' else _mark(c.mark) for c in unit.courses})
    return values
