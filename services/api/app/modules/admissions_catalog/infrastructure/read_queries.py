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

    def of_years(self, institution_id, year_ids):
        with self.sessions() as s:
            return frozenset(s.scalars(select(Row.id).where(
                Row.institution_id == institution_id, Row.academic_year_id.in_(year_ids))))
