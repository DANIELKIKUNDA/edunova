from sqlalchemy import select

from app.modules.official_documents.application.read_models import IssuedDocumentView
from app.modules.official_documents.infrastructure.sqlalchemy_repo import OfficialDocumentRow as Row


class SqlIssuedDocumentReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def diplomas_of(self, institution_id, award_ids):
        with self.sessions() as s:
            return dict(s.execute(select(Row.award_id, Row.id).where(
                Row.institution_id == institution_id, Row.award_id.in_(list(award_ids)), Row.state == 'issued')).tuples().all())

    def of_student(self, institution_id, student_id):
        """Never loads the PDF itself."""
        with self.sessions() as s:
            rows = s.execute(select(Row.id, Row.kind, Row.title, Row.serial_number, Row.state, Row.issued_at).where(
                Row.institution_id == institution_id, Row.student_id == student_id)
                .order_by(Row.issued_at.desc(), Row.id)).all()
        return tuple(IssuedDocumentView(*row) for row in rows)
