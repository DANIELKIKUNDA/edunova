from app.shared.infrastructure.spreadsheets import SpreadsheetReader, add_row, new_sheet, saved


class MarksSpreadsheets(SpreadsheetReader):
    def sheet(self, headings, rows):
        book, sheet = new_sheet('Cotes', headings, (24, 36, *(18 for _ in headings[2:])))
        for row in rows:
            add_row(sheet, row)
            sheet.cell(sheet.max_row, 1).number_format = '@'  # a matricule keeps its zeros
        help_sheet = book.create_sheet('Mode d’emploi')
        for line in ('Écrivez les cotes dans les colonnes des évaluations, puis renvoyez ce fichier dans EduNova.',
                     'Absent : écrivez ABS. Une dispense (EX) ou une absence justifiée (AJ) se note dans EduNova, avec son motif.',
                     'Une case vide ne change rien : elle n’efface pas une cote.'):
            help_sheet.append((line,))
        help_sheet.column_dimensions['A'].width = 110
        return saved(book)
