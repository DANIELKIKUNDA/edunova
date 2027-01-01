from __future__ import annotations
import json
import hmac
from hashlib import sha256
from datetime import UTC, datetime
from uuid import uuid4
from sqlalchemy import select, func, String, Integer, Text, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from app.shared.infrastructure.database import Base
from app.modules.institutional_analytics.domain.policies import ensure_archive_proof
from app.modules.institutional_analytics.domain import projection
from app.modules.campus.application.read_ports import CampusReads
from app.modules.teaching.application.read_ports import TeachingReads
from app.modules.assignments.application.read_ports import AssignmentReads
from app.modules.gradebook.application.read_ports import GradebookReads
from app.modules.campus_operations.application.read_ports import AttendanceReads
from app.modules.assessment.application.read_ports import AssessmentReads
from app.modules.knowledge_graph.application.read_ports import KnowledgeGraphReads


class InstitutionalAnalyticsSnapshotRow(Base):
    __tablename__='institutional_analytics_snapshots'
    id:Mapped[str]=mapped_column(String(64),primary_key=True)
    institution_id:Mapped[str]=mapped_column(String(64),index=True)
    scope_type:Mapped[str]=mapped_column(String(24),index=True)
    scope_id:Mapped[str|None]=mapped_column(String(64),nullable=True,index=True)
    academic_period_id:Mapped[str|None]=mapped_column(String(64),nullable=True,index=True)
    metric_contract_version:Mapped[int]=mapped_column(Integer,default=1)
    payload_json:Mapped[str]=mapped_column(Text)
    source_watermark:Mapped[str]=mapped_column(String(128))
    generated_at:Mapped[object]=mapped_column(DateTime(timezone=True),index=True)

class InstitutionalAnalyticsLiveReleaseRow(Base):
    """One immutable policy commitment per institution and *exact* live scope.

    No student IDs, raw scores, rates, or population member hashes are stored.
    A server-keyed HMAC commits to both population and released aggregates.
    A unique composite PK arbitrates simultaneous first releases.
    """
    __tablename__='institutional_analytics_live_releases'
    institution_id:Mapped[str]=mapped_column(String(64),primary_key=True)
    scope_key:Mapped[str]=mapped_column(String(64),primary_key=True)
    scope_json:Mapped[str]=mapped_column(Text)
    nonce:Mapped[str]=mapped_column(String(48))
    disclosure_hmac:Mapped[str]=mapped_column(String(64))
    contract_version:Mapped[int]=mapped_column(Integer,default=1)
    first_released_at:Mapped[object]=mapped_column(DateTime(timezone=True))

class SqlAlchemyInstitutionalAnalyticsRepository:
    '''Read-only projection over institutional bounded contexts. It never reads personal-library, tutor or private-study tables.'''
    def __init__(self,sf,campus:CampusReads,teaching:TeachingReads,assignments:AssignmentReads,
                 gradebooks:GradebookReads,attendance:AttendanceReads,assessments:AssessmentReads,
                 knowledge:KnowledgeGraphReads):
        self.sf=sf; self.campus=campus; self.teaching=teaching; self.assignments=assignments
        self.gradebooks=gradebooks; self.attendance=attendance; self.assessments=assessments
        self.knowledge=knowledge
    def descendant_program_ids(self,i,unit_id):
        return projection.descendant_program_ids(self.campus.units(i),unit_id)
    def cohort_ids_for_unit(self,i,unit_id,period_id=None):
        programs=self.descendant_program_ids(i,unit_id)
        if not programs:return ()
        return self.campus.active_cohort_ids(i,program_ids=programs,period_id=period_id)
    def snapshot_for_unit(self,i,unit_id,period_id=None,governed=False):
        cohorts=self.cohort_ids_for_unit(i,unit_id,period_id)
        if not cohorts:
            d=self._empty(i,period_id,None,None);d['scope']['academic_unit_id']=unit_id;return d
        ids=[]
        for c in cohorts: ids.extend(self.offering_ids(i,period_id,c))
        
        if not ids:
            d=self._empty(i,period_id,None,None);d['scope']['academic_unit_id']=unit_id;return d
        return self.snapshot(i,period_id,offering_ids=tuple(dict.fromkeys(ids)),academic_unit_id=unit_id,governed=governed)
    # Internal v4 population proof is NOT part of the published archive payload.
    # A random nonce + server-keyed HMAC prevents unkeyed ID-list dictionary
    # matching and does not disclose student identities through the API.
    def population_membership_proof(self,i,*,period_id=None,academic_unit_id=None,
                                    cohort_id=None,offering_id=None,nonce,secret):
        if not isinstance(secret,str) or len(secret)<32:
            raise RuntimeError('institutional_analytics_archive_secret_not_configured')
        if academic_unit_id:
            cohorts=self.cohort_ids_for_unit(i,academic_unit_id,period_id)
        elif offering_id:
            cohorts=self.teaching.cohort_ids(i,offering_id=offering_id,period_id=period_id,cohort_id=cohort_id)
        else:
            cohorts=self.teaching.cohort_ids(i,period_id=period_id,cohort_id=cohort_id)
        accounts=[]
        if cohorts:
            valid=self.campus.active_cohort_ids(i,cohort_ids=cohorts,period_id=period_id)
            accounts=self.campus.member_ids(i,valid)
        body=json.dumps({'version':4,'institution':i,'period':period_id,
            'unit':academic_unit_id,'cohort':cohort_id,'offering':offering_id,
            'nonce':nonce,'accounts':accounts},sort_keys=True,separators=(',',':'))
        return hmac.new(secret.encode(),body.encode(),sha256).hexdigest()

    def save_immutable_snapshot(self,i,payload,scope_type,scope_id=None,period_id=None,generated_at=None,metric_contract_version=1,private_proof=None):
        generated_at=generated_at or datetime.now(UTC)
        ensure_archive_proof(metric_contract_version,private_proof)
        stored=dict(payload)
        if private_proof is not None:
            stored['_internal_archive_proof']=private_proof
        canonical=json.dumps(stored,sort_keys=True,separators=(',',':'),ensure_ascii=False)
        digest=sha256(canonical.encode()).hexdigest()
        row=InstitutionalAnalyticsSnapshotRow(id=uuid4().hex,institution_id=i,scope_type=scope_type,scope_id=scope_id,academic_period_id=period_id,metric_contract_version=metric_contract_version,payload_json=canonical,source_watermark=digest,generated_at=generated_at)
        with self.sf() as s:s.add(row);s.commit();s.refresh(row)
        return {'id':row.id,'institution_id':i,'scope_type':scope_type,'scope_id':scope_id,'academic_period_id':period_id,'metric_contract_version':metric_contract_version,'payload':payload,'content_sha256':digest,'generated_at':row.generated_at}
    def list_snapshots(self,i,scope_type,scope_id=None,period_id=None,limit=50):
        with self.sf() as s:
            q=select(InstitutionalAnalyticsSnapshotRow).where(InstitutionalAnalyticsSnapshotRow.institution_id==i,InstitutionalAnalyticsSnapshotRow.scope_type==scope_type)
            if scope_id is not None:q=q.where(InstitutionalAnalyticsSnapshotRow.scope_id==scope_id)
            if period_id is not None:q=q.where(InstitutionalAnalyticsSnapshotRow.academic_period_id==period_id)
            rows=s.scalars(q.order_by(InstitutionalAnalyticsSnapshotRow.generated_at.desc()).limit(min(max(limit,1),200))).all()
            return tuple({'id':r.id,'scope_type':r.scope_type,'scope_id':r.scope_id,'academic_period_id':r.academic_period_id,'metric_contract_version':r.metric_contract_version,'payload':json.loads(r.payload_json),'stored_integrity_ok':sha256(r.payload_json.encode()).hexdigest()==r.source_watermark,'content_sha256':r.source_watermark,'generated_at':r.generated_at} for r in rows)
    def first_snapshot_id(self,i,scope_type,scope_id=None):
        """Earliest release for this institution and scope, across *all* periods.

        Looking only at the newest row or filtering by period creates a temporal
        differencing loophole. Never use history's client-controlled limit here.
        """
        with self.sf() as s:
            q=select(InstitutionalAnalyticsSnapshotRow.id).where(
                InstitutionalAnalyticsSnapshotRow.institution_id==i,
                InstitutionalAnalyticsSnapshotRow.scope_type==scope_type)
            if scope_id is None:
                q=q.where(InstitutionalAnalyticsSnapshotRow.scope_id.is_(None))
            else:
                q=q.where(InstitutionalAnalyticsSnapshotRow.scope_id==scope_id)
            return s.scalar(q.order_by(InstitutionalAnalyticsSnapshotRow.generated_at.asc(),
                                       InstitutionalAnalyticsSnapshotRow.id.asc()).limit(1))

    def check_or_lock_live_release(self,i,scope,projection,secret):
        try:
            return self._check_or_lock_live_release(i,scope,projection,secret)
        except SQLAlchemyError as exc:
            # The use case must not know the persistence library.
            raise RuntimeError('live_release_ledger_unavailable') from exc

    def _check_or_lock_live_release(self,i,scope,projection,secret):
        """Permanent per-scope release: never disclose a second changed projection.

        A content/personal-membership keyed commitment avoids storing identities.
        Optimistic insert with database PK resolves first-release races. This
        does NOT replace a production PostgreSQL transaction isolation test.
        """
        import secrets as crypto_secrets
        scope_json=json.dumps(scope,sort_keys=True,separators=(',',':'))
        scope_key=sha256(scope_json.encode()).hexdigest()
        payload=json.dumps(projection,sort_keys=True,separators=(',',':'),ensure_ascii=False)
        if not isinstance(secret,str) or len(secret)<32:
            return False
        for _ in range(2):
            with self.sf() as s:
                row=s.get(InstitutionalAnalyticsLiveReleaseRow,(i,scope_key))
                if row is not None:
                    if row.scope_json!=scope_json or row.contract_version!=1:
                        return False
                    nonce=row.nonce
                else:
                    nonce=crypto_secrets.token_hex(24)
                # Even if every rate happens to be unchanged, replacing one
                # learner may enable inference when other scopes are consulted.
                population_proof=self.population_membership_proof(i,
                    period_id=scope.get('academic_period_id'),
                    academic_unit_id=scope.get('academic_unit_id'),
                    cohort_id=scope.get('cohort_id'),
                    offering_id=scope.get('offering_id'),
                    nonce=nonce,secret=secret)
                msg=json.dumps({'contract_version':1,'institution':i,
                    'scope':scope,'nonce':nonce,'population_hmac':population_proof,
                    'projection':payload},sort_keys=True,separators=(',',':'))
                fingerprint=hmac.new(secret.encode(),msg.encode(),sha256).hexdigest()
                if row is not None:
                    return hmac.compare_digest(row.disclosure_hmac,fingerprint)
                try:
                    with s.begin_nested():
                        s.add(InstitutionalAnalyticsLiveReleaseRow(
                            institution_id=i,scope_key=scope_key,scope_json=scope_json,
                            nonce=nonce,disclosure_hmac=fingerprint,contract_version=1,
                            first_released_at=datetime.now(UTC)))
                    s.commit()
                    return True
                except IntegrityError:
                    pass  # simultaneous first release; re-read the winner
        return False

    def offering_ids(self,i,period_id=None,cohort_id=None):
        return self.teaching.offering_ids(i,period_id,cohort_id)
    def distinct_active_students(self,i,period_id=None,cohort_id=None,offering_id=None,academic_unit_id=None):
        """Disclosure denominator: DISTINCT learners, not enrollment rows or attendance events.

        The offering/academic-unit boundaries come from tenant-scoped institutional
        records. A student enrolled in multiple cohorts contributes only once.
        """
        if academic_unit_id:
            cohorts=self.cohort_ids_for_unit(i,academic_unit_id,period_id)
        elif offering_id:
            cohorts=self.teaching.cohort_ids(i,offering_id=offering_id,period_id=period_id,cohort_id=cohort_id)
        else:
            cohorts=self.teaching.cohort_ids(i,period_id=period_id,cohort_id=cohort_id)
        if not cohorts:return 0
        valid=self.campus.active_cohort_ids(i,cohort_ids=cohorts,period_id=period_id)
        return len(self.campus.member_ids(i,valid))

    def overlapping_cohort_disclosure_risk(self,i,period_id=None,cohort_id=None,
            offering_id=None,academic_unit_id=None,*,parent_population=None):
        """True if a releasable peer cohort differs from this audience by 1–2 people.

        Perform DISTINCT overlap arithmetic in SQL; never return student IDs or
        peer memberships to the application/API. This is a conservative, static
        peer-cohort guard (not protection against arbitrary cross-query attacks).
        Only active, offering-backed cohorts in the same institution and period
        are eligible peer views. Inactive/foreign enrollments cannot influence it.
        """
        if not any((cohort_id,offering_id,academic_unit_id)):
            return False
        if academic_unit_id:
            target_cohorts=self.cohort_ids_for_unit(i,academic_unit_id,period_id)
        elif offering_id:
            row=self.teaching.offering(i,offering_id)
            if projection.peer_view_unverifiable(row,period_id):return True
            target_cohorts=(row.cohort_id,)
            period_id=period_id or row.academic_period_id
        else:
            row=self.campus.active_cohort(i,cohort_id)
            if projection.peer_view_unverifiable(row,period_id):return True
            target_cohorts=(cohort_id,)
            period_id=period_id or row.academic_period_id
        if not target_cohorts:return False
        offered=self.teaching.cohort_ids(i,period_id=period_id)
        peers=self.campus.active_cohort_ids(i,cohort_ids=offered,period_id=period_id)
        target_size,counts=self.campus.overlap_counts(i,target_cohorts,peers)
        if parent_population is None:
            parent_population=self.distinct_active_students(i,period_id)
        return projection.peer_overlap_discloses(parent_population,target_size,counts)

    def period_population_overlap(self,i,previous_period_id,current_period_id,academic_unit_id=None):
        """Only return an overlap count to the service, never learner identities.

        SQL-side DISTINCT and institution predicates prevent duplicate records
        and foreign-tenant rows from inflating or hiding overlap.
        """
        program_ids=(self.descendant_program_ids(i,academic_unit_id)
                     if academic_unit_id else None)
        if academic_unit_id and not program_ids:return 0

        def population(pid):
            if not pid:return ()
            if academic_unit_id:
                return self.campus.active_cohort_ids(i,program_ids=program_ids,period_id=pid)
            offered=self.teaching.cohort_ids(i,period_id=pid)
            return self.campus.active_cohort_ids(i,cohort_ids=offered,period_id=pid)

        return self.campus.count_shared_members(i,population(previous_period_id),population(current_period_id))

    def snapshot(self,i,period_id=None,cohort_id=None,offering_id=None,offering_ids=None,academic_unit_id=None,governed=False):
        ids=tuple(offering_ids) if offering_ids is not None else ((offering_id,) if offering_id else self.offering_ids(i,period_id,cohort_id))
        if not ids:return self._empty(i,period_id,cohort_id,offering_id)
        offerings=self.teaching.offerings(i,ids)
        cohort_ids={x.cohort_id for x in offerings}
        # For Phase-15 governed decisions, an event is eligible only if its
        # learner is actively enrolled in the correct institutional cohort.
        # Legacy Lot-27 snapshots retain their original versioned semantics.
        eligible=projection.eligible_students(cohort_ids,
            self.campus.active_enrollments(i,cohort_ids) if governed and cohort_ids else ())
        off_cohort={o.id:o.cohort_id for o in offerings}
        enrolled=self.campus.count_active_enrollments(i,cohort_ids)
        sessions=self.teaching.sessions_of(i,ids)
        closed=self.attendance.closed_sessions(i,ids)
        recs=self.attendance.records_of([x.id for x in closed],i if governed else None)
        if governed:recs=projection.governed_attendance(recs,closed,off_cohort,eligible)
        attendance_source_trusted=not governed or projection.attendance_trusted(recs)
        assignments=self.assignments.released(i,ids)
        submissions=self.assignments.submitted(i,[a.id for a in assignments])
        if governed:submissions=projection.governed_submissions(submissions,assignments,off_cohort,eligible)
        unique_sub={(x.assignment_id,x.student_account_id) for x in submissions}
        enrollment_by_cohort={c:(len(eligible[c]) if governed else self.campus.cohort_size(c)) for c in cohort_ids}
        opportunities=projection.submission_opportunities(assignments,off_cohort,enrollment_by_cohort)
        gbs=self.gradebooks.of_offerings(i,ids)
        student_results=[]
        # Fail closed if any published, tenant-owned gradebook contains an
        # invalid scoring contract or contradictory validated marks.
        result_source_trusted=True
        for g in gbs:
            if governed and g.state!='published':continue
            comps=self.gradebooks.components_of(g.id,i if governed else None)
            if not comps:
                if governed:result_source_trusted=False
                continue
            if not governed:
                # Lot-27/legacy projections retain their prior published
                # contract; Phase-15 hardening applies only to governed
                # observatory queries, not historical archived dashboards.
                by=projection.legacy_marks_by_student(self.gradebooks.validated_marks(g.id))
                student_results+=projection.complete_results(by,comps,g.pass_percent)
                continue
            # The gradebook is considered unverifiable when its grading
            # contract is corrupted. It is not silently omitted to improve
            # the published pass rate of other students.
            if not projection.grading_contract_valid(g,comps,i):
                result_source_trusted=False
                continue
            marks=self.gradebooks.validated_marks(g.id,i)
            marks=[mark for mark in marks if mark.student_account_id in eligible.get(off_cohort.get(g.offering_id),set())]
            by=projection.governed_marks_by_student(marks,comps,i,g.id)
            if by is None:
                result_source_trusted=False
                continue
            student_results+=projection.complete_results(by,comps,g.pass_percent)
        complete=len(student_results); passed=sum(int(ok) for _,_,ok in student_results)
        result_accounts={stu for stu,_,_ in student_results}
        topics=self.teaching.topics(i,ids)
        contributors=projection.metric_contributors(recs,unique_sub,result_accounts) if governed else {}
        return {'_source_integrity':{'results.pass_rate':result_source_trusted,
            'attendance.attendance_rate':attendance_source_trusted},'_metric_contributors':contributors,'institution_id':i,'scope':{'academic_period_id':period_id,'academic_unit_id':academic_unit_id,'cohort_id':cohort_id,'offering_id':offering_id},'population':{'active_enrollments':enrolled,'offerings':len(offerings)},'teaching':projection.teaching_figures(sessions,topics),'attendance':projection.attendance_figures(recs),'assignments':{'assignments':len(assignments),'submission_opportunities':opportunities,'submitted':len(unique_sub),'submission_rate':self.pct(len(unique_sub),opportunities)},'results':{'complete_results':complete,'passed':passed,'pass_rate':self.pct(passed,complete)},'_student_results':student_results}

    def pedagogical_intelligence(self,i,period_id=None,cohort_id=None,offering_id=None,offering_ids=None):
        ids=tuple(offering_ids) if offering_ids is not None else ((offering_id,) if offering_id else self.offering_ids(i,period_id,cohort_id))
        if not ids:return projection.empty_intelligence()
        courses=tuple({x.course_id for x in self.teaching.offerings(i,ids)})
        bpids=[x.id for x in self.assessments.blueprints_of_courses(courses)]
        aids=[x.id for x in self.assessments.attempts_in_state(bpids,'submitted')]
        results=self.assessments.results_of_attempts(aids)
        nodes=self.knowledge.published_concepts(i,courses)
        node_ids=[x.id for x in nodes]
        rels=self.knowledge.published_relations(i,node_ids)
        return {'assessment':projection.assessment_figures(results),'knowledge_graph':projection.knowledge_figures(nodes,rels)}
    pct=staticmethod(projection.pct)
    _empty=staticmethod(projection.empty_snapshot)
