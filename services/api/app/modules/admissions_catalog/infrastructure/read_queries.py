from sqlalchemy import select

from app.modules.admissions_catalog.infrastructure.sqlalchemy_repo import AdmissionCampaignRow as Row


class SqlCampaignReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def programmes(self, institution_id):
        """The programme each campaign recruits for."""
        with self.sessions() as s:
            return dict(s.execute(select(Row.id, Row.program_unit_id).where(
                Row.institution_id == institution_id)).tuples().all())
