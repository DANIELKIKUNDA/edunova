import json

from sqlalchemy import DateTime, Integer, String, Text, update
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.student_holds.domain.model import HoldRules, Process
from app.shared.infrastructure.database import Base


class StudentHoldRulesRow(Base):
    __tablename__ = 'student_hold_rules'
    institution_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    blocked_json: Mapped[str] = mapped_column(Text)
    row_version: Mapped[int] = mapped_column(Integer)
    updated_by: Mapped[str] = mapped_column(String(64))
    updated_at: Mapped[object] = mapped_column(DateTime(timezone=True))


class SqlStudentHoldRepository:
    def __init__(self, sessions):
        self.sessions = sessions

    def rules(self, institution_id):
        with self.sessions() as s:
            r = s.get(StudentHoldRulesRow, institution_id)
            return HoldRules(r.institution_id, frozenset(Process(c) for c in json.loads(r.blocked_json)),
                             r.row_version, r.updated_by, r.updated_at) if r else None

    def save(self, rules):
        values = {'blocked_json': json.dumps(sorted(rules.blocked)), 'row_version': rules.row_version,
                  'updated_by': rules.updated_by, 'updated_at': rules.updated_at}
        with self.sessions() as s:
            if rules.row_version == 1:
                s.add(StudentHoldRulesRow(institution_id=rules.institution_id, **values))
            elif s.execute(update(StudentHoldRulesRow).where(
                    StudentHoldRulesRow.institution_id == rules.institution_id,
                    StudentHoldRulesRow.row_version == rules.row_version - 1).values(**values)).rowcount != 1:
                s.rollback()
                raise ValueError('hold_rules_concurrent_modification')
            s.commit()
