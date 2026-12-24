from __future__ import annotations
from collections import defaultdict
import json
import hmac
from hashlib import sha256
from math import isfinite
from datetime import UTC, datetime
from uuid import uuid4
from sqlalchemy import select, func, String, Integer, Text, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from app.shared.infrastructure.database import Base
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
        rows=self.campus.units(i)
        children=defaultdict(list)
        for r in rows: children[r.parent_id].append(r)
        out=[]; stack=[unit_id]; seen=set()
        while stack:
            cur=stack.pop()
            if cur in seen: continue
            seen.add(cur)
            for r in children.get(cur,[]):
                if r.kind=='program': out.append(r.id)
                stack.append(r.id)
        root=next((r for r in rows if r.id==unit_id),None)
        if root and root.kind=='program': out.append(root.id)
        return tuple(dict.fromkeys(out))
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
        if metric_contract_version>=4 and not private_proof:
            raise ValueError('institutional_analytics_v4_proof_required')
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
            if not row or (period_id and row.academic_period_id!=period_id):return True
            target_cohorts=(row.cohort_id,)
            period_id=period_id or row.academic_period_id
        else:
            row=self.campus.active_cohort(i,cohort_id)
            if not row or (period_id and row.academic_period_id!=period_id):return True
            target_cohorts=(cohort_id,)
            period_id=period_id or row.academic_period_id
        if not target_cohorts:return False
        offered=self.teaching.cohort_ids(i,period_id=period_id)
        peers=self.campus.active_cohort_ids(i,cohort_ids=offered,period_id=period_id)
        target_size,counts=self.campus.overlap_counts(i,target_cohorts,peers)
        if parent_population is None:
            parent_population=self.distinct_active_students(i,period_id)
        if type(parent_population) is not int or target_size>parent_population:
            return True  # incoherent membership: no statistical release
        for peer_size,intersection in counts:
            if peer_size>parent_population or intersection>min(target_size,peer_size):
                return True  # contradictory populations must fail closed
            if peer_size<3 or intersection==0:
                continue
            peer_complement=parent_population-peer_size
            # A peer whose own release would be blocked by the parent
            # complement rule cannot be used to derive this difference.
            if peer_complement not in (0,) and peer_complement<3:
                continue
            only_target=target_size-intersection
            only_peer=peer_size-intersection
            if (0<only_target<3) or (0<only_peer<3):
                return True
        return False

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
        eligible={c:set() for c in cohort_ids}
        if governed and cohort_ids:
            for e in self.campus.active_enrollments(i,cohort_ids):
                eligible[e.cohort_id].add(e.student_account_id)
        off_cohort={o.id:o.cohort_id for o in offerings}
        enrolled=self.campus.count_active_enrollments(i,cohort_ids)
        sessions=self.teaching.sessions_of(i,ids)
        valid_sessions=[x for x in sessions if x.state!='cancelled']; completed=sum(x.state=='completed' for x in valid_sessions)
        closed=self.attendance.closed_sessions(i,ids)
        recs=self.attendance.records_of([x.id for x in closed],i if governed else None)
        if governed:
            sid_off={x.id:x.offering_id for x in closed}
            recs=[r for r in recs if r.student_account_id in eligible.get(off_cohort.get(sid_off.get(r.attendance_session_id)),set()) and r.review=='clear']
        ast=defaultdict(int)
        attendance_source_trusted=(not governed or all(
            r.status in ('present','late','absent','justified') for r in recs))
        for r in recs:ast[r.status]+=1
        assignments=self.assignments.released(i,ids)
        submissions=self.assignments.submitted(i,[a.id for a in assignments])
        if governed:
            a_off={a.id:a.offering_id for a in assignments}
            submissions=[sub for sub in submissions if sub.student_account_id in
              eligible.get(off_cohort.get(a_off.get(sub.assignment_id)),set())]
        unique_sub={(x.assignment_id,x.student_account_id) for x in submissions}
        opportunities=0
        enrollment_by_cohort={c:(len(eligible[c]) if governed else self.campus.cohort_size(c)) for c in cohort_ids}
        for a in assignments:opportunities+=enrollment_by_cohort.get(off_cohort.get(a.offering_id),0)
        gbs=self.gradebooks.of_offerings(i,ids)
        complete=passed=0; student_results=[]; result_accounts=set()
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
                legacy_marks=self.gradebooks.validated_marks(g.id)
                legacy_by=defaultdict(dict)
                for mark in legacy_marks:legacy_by[mark.student_account_id][mark.component_id]=mark
                for stu,mm in legacy_by.items():
                    if not all(c.id in mm for c in comps):continue
                    if any(mm[c.id].attendance in ('justified_absence','exempt') or mm[c.id].score is None for c in comps):continue
                    total=0.0
                    for c in comps:
                        mark=mm[c.id]
                        score=0.0 if mark.attendance=='absent' else float(mark.score)
                        total+=(score/float(c.max_score)*100)*(float(c.weight_percent)/100)
                    complete+=1;result_accounts.add(stu)
                    ok=total>=float(g.pass_percent)
                    passed+=int(ok);student_results.append((stu,total,ok))
                continue
            # The gradebook is considered unverifiable when its grading
            # contract is corrupted. It is not silently omitted to improve
            # the published pass rate of other students.
            valid_contract=(isfinite(float(g.pass_percent)) and 0<=g.pass_percent<=100
                and all(isfinite(float(c.max_score)) and float(c.max_score)>0 and
                        isfinite(float(c.weight_percent)) and float(c.weight_percent)>0 and
                        c.institution_id==i and c.gradebook_id==g.id for c in comps)
                and abs(sum(float(c.weight_percent) for c in comps)-100)<0.01)
            if not valid_contract:
                if governed:result_source_trusted=False
                continue
            marks=self.gradebooks.validated_marks(g.id,i if governed else None)
            if governed:
                marks=[mark for mark in marks if mark.student_account_id in eligible.get(off_cohort.get(g.offering_id),set())]
            by=defaultdict(dict)
            contradictory=False
            components={c.id:c for c in comps}
            for mark in marks:
                # Prevent foreign components, duplicated mark rows or invalid
                # scores from being reinterpreted as a legitimate grade.
                comp=components.get(mark.component_id)
                if not comp or mark.institution_id!=i or mark.gradebook_id!=g.id:
                    contradictory=True;continue
                if mark.component_id in by[mark.student_account_id]:
                    contradictory=True;continue
                if (mark.attendance not in ('present','absent','justified_absence','exempt') or
                    (mark.attendance=='present' and
                     (mark.score is None or not isfinite(float(mark.score)) or
                      not 0<=float(mark.score)<=float(comp.max_score))) or
                    (mark.attendance=='absent' and mark.score is not None and
                     (not isfinite(float(mark.score)) or float(mark.score)!=0))):
                    contradictory=True;continue
                by[mark.student_account_id][mark.component_id]=mark
            if contradictory:
                if governed:result_source_trusted=False
                continue
            for stu, mm in by.items():
                if not all(c.id in mm for c in comps):continue
                if any(mm[c.id].attendance in ('justified_absence','exempt') or mm[c.id].score is None for c in comps):continue
                total=0.0
                for c in comps:
                    mark=mm[c.id];score=0.0 if mark.attendance=='absent' else float(mark.score)
                    total+=(score/float(c.max_score)*100)*(float(c.weight_percent)/100)
                complete+=1;result_accounts.add(stu);ok=total>=float(g.pass_percent);passed+=int(ok);student_results.append((stu,total,ok))
        topics=self.teaching.topics(i,ids)
        taught=sum(t.state=='taught' for t in topics); topic_total=sum(t.state!='skipped' for t in topics)
        total_att=sum(ast.values()); present=ast['present']+ast['late']
        # Internal-only disclosure metadata: repeated sessions or multiple
        # gradebooks for one student do not create three distinct people.
        contributors={'attendance.attendance_rate':len({r.student_account_id for r in recs}),
                      'assignments.submission_rate':len({student for _,student in unique_sub}),
                      'results.pass_rate':len(result_accounts)} if governed else {}
        return {'_source_integrity':{'results.pass_rate':result_source_trusted,
            'attendance.attendance_rate':attendance_source_trusted},'_metric_contributors':contributors,'institution_id':i,'scope':{'academic_period_id':period_id,'academic_unit_id':academic_unit_id,'cohort_id':cohort_id,'offering_id':offering_id},'population':{'active_enrollments':enrolled,'offerings':len(offerings)},'teaching':{'sessions_total':len(valid_sessions),'sessions_completed':completed,'completion_rate':self.pct(completed,len(valid_sessions)),'topics_total':topic_total,'topics_taught':taught,'syllabus_coverage_rate':self.pct(taught,topic_total)},'attendance':{'records':total_att,'present':ast['present'],'late':ast['late'],'absent':ast['absent'],'justified':ast['justified'],'attendance_rate':self.pct(present,total_att),'absence_rate':self.pct(ast['absent'],total_att)},'assignments':{'assignments':len(assignments),'submission_opportunities':opportunities,'submitted':len(unique_sub),'submission_rate':self.pct(len(unique_sub),opportunities)},'results':{'complete_results':complete,'passed':passed,'pass_rate':self.pct(passed,complete)},'_student_results':student_results}

    def pedagogical_intelligence(self,i,period_id=None,cohort_id=None,offering_id=None,offering_ids=None):
        ids=tuple(offering_ids) if offering_ids is not None else ((offering_id,) if offering_id else self.offering_ids(i,period_id,cohort_id))
        if not ids:return {'assessment':{'attempts':0,'average_percent':None,'pass_rate':None,'by_bloom':{}},'knowledge_graph':{'published_concepts':0,'published_relations':0,'courses_covered':0}}
        courses=tuple({x.course_id for x in self.teaching.offerings(i,ids)})
        bpids=[x.id for x in self.assessments.blueprints_of_courses(courses)]
        aids=[x.id for x in self.assessments.attempts_in_state(bpids,'submitted')]
        results=self.assessments.results_of_attempts(aids)
        bloom_sum=defaultdict(float); bloom_n=defaultdict(int)
        for r in results:
            for k,v in (r.by_bloom or {}).items():
                if isinstance(v,(int,float)): bloom_sum[k]+=float(v); bloom_n[k]+=1
        by_bloom={k:round(bloom_sum[k]/bloom_n[k],2) for k in sorted(bloom_sum)}
        avg=round(sum(r.percent for r in results)/len(results),2) if results else None
        passed=sum(bool(r.passed) for r in results)
        nodes=self.knowledge.published_concepts(i,courses)
        node_ids=[x.id for x in nodes]
        rels=self.knowledge.published_relations(i,node_ids)
        return {'assessment':{'attempts':len(results),'average_percent':avg,'pass_rate':self.pct(passed,len(results)),'by_bloom':by_bloom},'knowledge_graph':{'published_concepts':len(nodes),'published_relations':len(rels),'courses_covered':len({x.course_id for x in nodes if x.course_id})}}
    @staticmethod
    def pct(n,d):return round(n/d*100,2) if d else None
    @staticmethod
    def _empty(i,p,c,o):return {'institution_id':i,'scope':{'academic_period_id':p,'academic_unit_id':None,'cohort_id':c,'offering_id':o},'population':{'active_enrollments':0,'offerings':0},'teaching':{'sessions_total':0,'sessions_completed':0,'completion_rate':None,'topics_total':0,'topics_taught':0,'syllabus_coverage_rate':None},'attendance':{'records':0,'present':0,'late':0,'absent':0,'justified':0,'attendance_rate':None,'absence_rate':None},'assignments':{'assignments':0,'submission_opportunities':0,'submitted':0,'submission_rate':None},'results':{'complete_results':0,'passed':0,'pass_rate':None},'_student_results':[]}
