from sqlalchemy import select
from datetime import datetime, timezone
from app.modules.academic_delivery.application.read_ports import AcademicDeliveryReads
from app.modules.campus_operations.application.read_ports import AttendanceReads
from app.modules.assessment.application.read_ports import AssessmentReads
from app.modules.gradebook.application.read_ports import GradebookReads
from app.modules.campus_operations.application.contracts import AttendanceStatus
from app.modules.pedagogical_intelligence.domain.evidence import (
    assessment_candidates, canonical_points, catalog_of, count_score_discrepancies,
    ensure_blueprint_binding_unchanged, ensure_blueprint_in_course, ensure_curriculum_link,
    ensure_question_in_course, ensure_question_mapping_unchanged, latest_graded_attempts,
    must_suppress_reconciliation, objective_evidence, objective_progression, offering_evidence,
    presented_question_ids, reconciliation_report, referenced_attempt_ids,
    # Re-exported under their former names for existing callers.
    mapping_timing as _mapping_timing, question_result_rows as _question_result_rows,  # noqa: F401
    valid_graded_result as _valid_graded_result,  # noqa: F401
)

class SqlPedagogicalEvidenceRepository:
    """Read-only canonical evidence projection. Never derives student diagnoses."""
    def __init__(self, sf, delivery: AcademicDeliveryReads, attendance: AttendanceReads,
                 assessments: AssessmentReads, gradebooks: GradebookReads):
        self.sf=sf; self.delivery=delivery; self.attendance=attendance
        self.assessments=assessments; self.gradebooks=gradebooks
    def offering_signal(self, institution_id: str, offering_id: str, allowed_accounts=None):
        """Aggregate only canonical results for the active offering cohort."""
        with self.sf() as s:
            link=self.delivery.offering_link(institution_id,offering_id)
            ensure_curriculum_link(link)
            published=self.delivery.results_of_offering(institution_id,offering_id,
                                                        link.curriculum_course_id,allowed_accounts)
            closed=self.attendance.closed_session_ids(institution_id,offering_id)
            attendance=self.attendance.records(institution_id,closed,allowed_accounts)
            return offering_evidence(
                link.curriculum_course_id,published,closed,attendance,allowed_accounts,
                known_statuses={x.value for x in AttendanceStatus},
                attended_statuses={AttendanceStatus.PRESENT.value,AttendanceStatus.LATE.value})

from sqlalchemy import String, DateTime, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.shared.infrastructure.database import Base
from app.modules.assessment.application.contracts import verified_auto_sum, verified_snapshot_auto_sum

class PedagogicalObjectiveRow(Base):
    __tablename__='pedagogical_learning_objectives'
    __table_args__=(UniqueConstraint('institution_id','curriculum_course_id','objective_id',name='uq_pedintel_objective_course'),)
    id:Mapped[str]=mapped_column(String(64),primary_key=True)
    institution_id:Mapped[str]=mapped_column(String(64),index=True)
    curriculum_course_id:Mapped[str]=mapped_column(String(64),index=True)
    objective_id:Mapped[str]=mapped_column(String(120),index=True)
    title:Mapped[str]=mapped_column(String(500))
    created_at:Mapped[object]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))

class PedagogicalQuestionObjectiveRow(Base):
    __tablename__='pedagogical_question_objectives'
    question_id:Mapped[str]=mapped_column(String(64),primary_key=True)
    institution_id:Mapped[str]=mapped_column(String(64),index=True)
    curriculum_course_id:Mapped[str]=mapped_column(String(64),index=True)
    objective_id:Mapped[str]=mapped_column(String(120),index=True)
    created_at:Mapped[object]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))

class PedagogicalBlueprintOfferingRow(Base):
    __tablename__='pedagogical_blueprint_offerings'
    blueprint_id:Mapped[str]=mapped_column(String(64),primary_key=True)
    institution_id:Mapped[str]=mapped_column(String(64),index=True)
    offering_id:Mapped[str]=mapped_column(String(64),index=True)
    curriculum_course_id:Mapped[str]=mapped_column(String(64),index=True)
    created_at:Mapped[object]=mapped_column(DateTime(timezone=True),default=lambda:datetime.now(timezone.utc))

class SqlObjectiveEvidenceRepository(SqlPedagogicalEvidenceRepository):
    def upsert_objective(self,institution_id,curriculum_course_id,objective_id,title):
        from uuid import uuid4
        with self.sf() as s:
            row=s.scalar(select(PedagogicalObjectiveRow).where(PedagogicalObjectiveRow.institution_id==institution_id,PedagogicalObjectiveRow.curriculum_course_id==curriculum_course_id,PedagogicalObjectiveRow.objective_id==objective_id))
            if row: row.title=title
            else:s.add(PedagogicalObjectiveRow(id=uuid4().hex,institution_id=institution_id,curriculum_course_id=curriculum_course_id,objective_id=objective_id,title=title))
            s.commit()
    def map_question(self,institution_id,curriculum_course_id,objective_id,question_id):
        with self.sf() as s:
            obj=s.scalar(select(PedagogicalObjectiveRow).where(PedagogicalObjectiveRow.institution_id==institution_id,PedagogicalObjectiveRow.curriculum_course_id==curriculum_course_id,PedagogicalObjectiveRow.objective_id==objective_id))
            q=self.assessments.question(question_id)
            if not obj: raise ValueError('pedintel_objective_not_found')
            ensure_question_in_course(q,curriculum_course_id)
            values=dict(question_id=question_id,institution_id=institution_id,curriculum_course_id=curriculum_course_id,objective_id=objective_id)
            old=s.get(PedagogicalQuestionObjectiveRow,question_id)
            if old:
                ensure_question_mapping_unchanged(old,values)
                return  # idempotent; an existing mapping must never be updated
            self._insert_immutable(s,PedagogicalQuestionObjectiveRow,'question_id',question_id,values,
                                   ensure_question_mapping_unchanged)
    def bind_blueprint(self,institution_id,offering_id,curriculum_course_id,blueprint_id):
        with self.sf() as s:
            b=self.assessments.blueprint(blueprint_id)
            ensure_blueprint_in_course(b,curriculum_course_id)
            values=dict(blueprint_id=blueprint_id,institution_id=institution_id,offering_id=offering_id,curriculum_course_id=curriculum_course_id)
            old=s.get(PedagogicalBlueprintOfferingRow,blueprint_id)
            if old:
                ensure_blueprint_binding_unchanged(old,values)
                return
            self._insert_immutable(s,PedagogicalBlueprintOfferingRow,'blueprint_id',blueprint_id,values,
                                   ensure_blueprint_binding_unchanged)
    @staticmethod
    def _insert_immutable(s, model, key_column, key, values, ensure_unchanged):
        """Atomic insert-if-absent + verification; a simultaneous writer never gets overwritten."""
        dialect=s.get_bind().dialect.name
        if dialect=='postgresql':
            from sqlalchemy.dialects.postgresql import insert
            stmt=insert(model).values(**values).on_conflict_do_nothing(index_elements=[key_column])
            s.execute(stmt)
        elif dialect=='sqlite':  # local regression only; PostgreSQL is the production target
            from sqlalchemy.dialects.sqlite import insert
            stmt=insert(model).values(**values).on_conflict_do_nothing(index_elements=[key_column])
            s.execute(stmt)
        else:
            raise RuntimeError('pedintel_unsupported_atomic_mapping_dialect')
        persisted=s.get(model,key)
        ensure_unchanged(persisted,values)
        s.commit()
    def _graded_evidence(self,s,institution_id,offering_id,allowed_accounts):
        """Read, in the caller's session, everything the objective aggregates are computed from."""
        link=self.delivery.offering_link(institution_id,offering_id)
        ensure_curriculum_link(link)
        course=link.curriculum_course_id
        objs=s.scalars(select(PedagogicalObjectiveRow).where(PedagogicalObjectiveRow.institution_id==institution_id,PedagogicalObjectiveRow.curriculum_course_id==course)).all()
        binds=s.scalars(select(PedagogicalBlueprintOfferingRow).where(PedagogicalBlueprintOfferingRow.institution_id==institution_id,PedagogicalBlueprintOfferingRow.offering_id==offering_id,PedagogicalBlueprintOfferingRow.curriculum_course_id==course)).all()
        real_blueprints=self.assessments.blueprints({x.blueprint_id for x in binds},course)
        blueprint_ids={b.id for b in real_blueprints}
        blueprint_pass={b.id:b.pass_percent for b in real_blueprints}
        attempts=latest_graded_attempts(self.assessments.graded_attempts(blueprint_ids,allowed_accounts))
        results=self.assessments.results_of_attempts({a.id for a in attempts})
        ids=presented_question_ids(attempts)
        catalog=catalog_of(self.assessments.questions(ids)) if ids else {}
        maps=s.scalars(select(PedagogicalQuestionObjectiveRow).where(PedagogicalQuestionObjectiveRow.institution_id==institution_id,PedagogicalQuestionObjectiveRow.curriculum_course_id==course)).all()
        mapped={m.question_id for m in maps}
        points=canonical_points(self.assessments.questions(mapped,course)) if mapped else {}
        return objs,results,attempts,catalog,blueprint_pass,maps,points,course
    def objective_signals(self,institution_id,offering_id,allowed_accounts=None):
        with self.sf() as s:
            evidence=self._graded_evidence(s,institution_id,offering_id,allowed_accounts)
            return objective_evidence(*evidence,allowed_accounts,
                                      verified_auto_sum=verified_auto_sum,
                                      verified_snapshot_auto_sum=verified_snapshot_auto_sum)
    def objective_trends(self,institution_id,offering_id,allowed_accounts=None):
        """Assessment-by-assessment objective evidence; aggregate only, no learner profiling."""
        with self.sf() as s:
            evidence=self._graded_evidence(s,institution_id,offering_id,allowed_accounts)
            return objective_progression(*evidence,
                                         verified_auto_sum=verified_auto_sum,
                                         verified_snapshot_auto_sum=verified_snapshot_auto_sum)

    def gradebook_assessment_reconciliation(self, institution_id, offering_id, allowed_accounts=None):
        """Read-only corroboration of *candidate* assessment references in a published gradebook.

        Gradebook source_ref is staff-editable. Even an exact score match does NOT
        authenticate the reference or certify the gradebook or jury publication.
        Never return individual marks or identities; suppress groups of <3.
        """
        from app.modules.gradebook.application.contracts import GradebookState, ComponentKind
        with self.sf() as s:
            link=self.delivery.offering_link(institution_id,offering_id)
            ensure_curriculum_link(link)
            g=self.gradebooks.of_offering(institution_id,offering_id)
            if not g or g.state != GradebookState.PUBLISHED.value:
                return reconciliation_report(offering_id,'no_published_gradebook')
            comps=self.gradebooks.components(institution_id,g.id,
                [ComponentKind.TEST.value,ComponentKind.EXAM.value])
            component_map={c.id:c for c in comps}
            if not component_map or allowed_accounts is not None and not allowed_accounts:
                return reconciliation_report(offering_id,'no_candidate_links')
            marks=self.gradebooks.marks(institution_id,g.id,list(component_map),allowed_accounts)
            candidate=assessment_candidates(marks)
            if not candidate:
                return reconciliation_report(offering_id,'no_candidate_links')
            # Suppress before querying referenced attempts.
            if must_suppress_reconciliation(allowed_accounts,candidate):
                return reconciliation_report(offering_id,'suppressed')
            ref_ids=referenced_attempt_ids(candidate)
            attempts={a.id:a for a in self.assessments.attempts(ref_ids)}
            results={r.attempt_id:r for r in self.assessments.results_of_attempts(ref_ids)}
            binds={b.blueprint_id for b in s.scalars(select(PedagogicalBlueprintOfferingRow).where(
                PedagogicalBlueprintOfferingRow.institution_id==institution_id,
                PedagogicalBlueprintOfferingRow.offering_id==offering_id,
                PedagogicalBlueprintOfferingRow.curriculum_course_id==link.curriculum_course_id)).all()}
            blueprint_ids={b.id for b in self.assessments.blueprints(binds,link.curriculum_course_id)}
            discrepancies=count_score_discrepancies(
                candidate,component_map,attempts,results,blueprint_ids,link.curriculum_course_id,
                verified_snapshot_auto_sum=verified_snapshot_auto_sum)
            return reconciliation_report(
                offering_id,'candidate_scores_consistent' if not discrepancies else 'manual_review_required',
                len(candidate),discrepancies)
