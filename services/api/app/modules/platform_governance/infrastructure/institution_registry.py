"""Platform-only institution control state; no access to student records."""
from datetime import UTC
from sqlalchemy import String, Integer, DateTime, select, update
from app.modules.campus.application.platform_ports import CampusPlatformPort
from sqlalchemy.orm import Mapped, mapped_column
from app.shared.infrastructure.database import Base
from app.modules.platform_governance.domain.model import ensure_institution_can_change_state

class PlatformInstitutionControlRow(Base):
    __tablename__ = 'platform_institution_controls'
    institution_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    state: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False)
    changed_by: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False)

class InstitutionControlRepository:
    def __init__(self, session_factory, campus: CampusPlatformPort): self.sf = session_factory; self.campus = campus
    @staticmethod
    def serialize(row):
        return {'institution_id':row.institution_id,'state':row.state,'reason':row.reason,
                'row_version':row.row_version,'changed_by':row.changed_by,'updated_at':row.updated_at.isoformat()}
    def list(self):
        with self.sf() as s:
            return [self.serialize(x) for x in s.scalars(select(PlatformInstitutionControlRow).order_by(PlatformInstitutionControlRow.institution_id)).all()]
    def directory(self, *, limit=50, offset=0, state=None, search=None):
        """Institution metadata only: no memberships, student or financial records."""
        total, rows = self.campus.institution_page(limit=limit, offset=offset, state=state, search=search)
        return {'total': total, 'limit': limit, 'offset': offset, 'items': [
            {'institution_id': x.id, 'name': x.name, 'slug': x.slug,
             'country_code': x.country_code, 'city': x.city, 'state': x.state,
             'row_version': x.row_version} for x in rows]}

    def statistics(self):
        """Only aggregated institution counts; never expose tenant personal data."""
        counts = self.campus.institution_counts()
        return {'total': sum(counts.values()), 'active': counts.get('active', 0),
                'suspended': counts.get('suspended', 0), 'archived': counts.get('archived', 0)}

    def change(self, institution_id, state, reason, actor, now, expected_version):
        with self.sf() as s:
            canonical=self.campus.institution(s,institution_id)
            if canonical is None: raise ValueError('campus_institution_not_found')
            ensure_institution_can_change_state(canonical.state)
            old=s.get(PlatformInstitutionControlRow,institution_id)
            if old is None:
                if expected_version is not None: raise ValueError('institution_control_concurrent_modification')
                row=PlatformInstitutionControlRow(institution_id=institution_id,state=state,reason=reason,row_version=1,changed_by=actor,updated_at=now)
                s.add(row)
                self.campus.set_institution_state(s,institution_id,state,now)
                s.commit();return self.serialize(row)
            if expected_version is None or old.row_version != expected_version:
                raise ValueError('institution_control_concurrent_modification')
            result=s.execute(update(PlatformInstitutionControlRow).where(
                PlatformInstitutionControlRow.institution_id==institution_id,
                PlatformInstitutionControlRow.row_version==expected_version
            ).values(state=state,reason=reason,row_version=expected_version+1,changed_by=actor,updated_at=now))
            if result.rowcount != 1: s.rollback();raise ValueError('institution_control_concurrent_modification')
            self.campus.set_institution_state(s,institution_id,state,now)
            s.commit()
            return {'institution_id':institution_id,'state':state,'reason':reason,'row_version':expected_version+1,'changed_by':actor,'updated_at':now.isoformat()}
