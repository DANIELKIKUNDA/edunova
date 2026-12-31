from sqlalchemy import select

from app.modules.official_documents.application.read_models import IssuedDocumentView
from app.modules.official_documents.infrastructure.sqlalchemy_repo import OfficialDocumentRow as Row


class SqlIssuedDocumentReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def of_student(self, institution_id, student_id):
        """Never loads the PDF itself."""
        with self.sessions() as s:
            rows = s.execute(select(Row.id, Row.kind, Row.title, Row.serial_number, Row.state, Row.issued_at).where(
                Row.institution_id == institution_id, Row.student_id == student_id)
                .order_by(Row.issued_at.desc(), Row.id)).all()
        return tuple(IssuedDocumentView(*row) for row in rows)
