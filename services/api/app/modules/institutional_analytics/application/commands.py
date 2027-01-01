"""Write side of institutional_analytics: each command is one transaction."""
from __future__ import annotations
from app.modules.access_control.application.contracts import Permission as P, may_somewhere
from app.modules.institutional_analytics.domain import governance
from app.modules.institutional_analytics.domain.governance import InstitutionalAnalyticsPolicy
from app.shared.application.ports.unit_of_work import transactional
import json
import os
import secrets
import hmac
from hashlib import sha256
from math import isfinite
from app.modules.institutional_analytics.application.ports import CampusAccess
from app.modules.institutional_analytics.domain.model import *
from app.modules.institutional_analytics.domain.policies import (
    ensure_comparable_periods, ensure_distinct_periods, ensure_offering_in_dashboard_scope,
    ensure_valid_snapshot_scope, snapshot_scope)


class InstitutionalAnalyticsCommands(InstitutionalAnalyticsPolicy):
    def __init__(self, queries, unit_of_work, repo,campus:CampusAccess,teaching,audit=None):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo;self.campus=campus;self.teaching=teaching;self.audit=audit
    def _legacy_governed(self,actor,i,*,academic_period_id=None,academic_unit_id=None,
                         cohort_id=None,offering_id=None):
        return self._legacy_view(i,self._governed_brief(actor,i,academic_period_id=academic_period_id,
            academic_unit_id=academic_unit_id,cohort_id=cohort_id,offering_id=offering_id))
    def _governed_brief(self,actor,i,*,academic_period_id=None,academic_unit_id=None,
                        cohort_id=None,offering_id=None):
        member=self.queries.authorize(actor,i,offering_id)
        if self.queries.own_courses_only(member):
            if academic_unit_id:
                raise PermissionError('institutional_analytics_teacher_unit_denied')
            # _authorize checks assignment; validate tenant AND bound scope.
            off=self.teaching.offering(i,offering_id)
            if not off:raise ValueError('institutional_analytics_offering_not_found')
            ensure_offering_in_dashboard_scope(off,academic_period_id,cohort_id)
            data=self.repo.snapshot(i,academic_period_id,cohort_id,offering_id,governed=True)
            audience=self.repo.distinct_active_students(i,academic_period_id,cohort_id,offering_id)
            metrics=self.queries.governed_metrics(data,audience)
            hierarchy=self.queries.nested_scope_disclosure_safe(i,audience,
                academic_period_id=academic_period_id,cohort_id=cohort_id,offering_id=offering_id)
            peers=(not self.repo.overlapping_cohort_disclosure_risk(i,
                academic_period_id,cohort_id,offering_id)) if hierarchy and governance.population_is_disclosable(audience) else True
            temporal_safe=True
            if governance.population_is_disclosable(audience) and hierarchy and peers:
                temporal_safe=self.queries.temporal_release_safe(i,
                    {'academic_period_id':academic_period_id,'academic_unit_id':None,
                     'cohort_id':cohort_id,'offering_id':offering_id},metrics)
            if not hierarchy:self.queries.suppress_nested_metrics(metrics)
            elif not temporal_safe:self.queries.suppress_nested_metrics(metrics,'temporal_disclosure_suppressed')
            elif not peers:self.queries.suppress_nested_metrics(metrics,'suppressed_overlapping_scope')
            status=governance.disclosure_status(audience,hierarchy,peers,temporal_safe)
            brief={'scope':data['scope'],'metrics':metrics,
                   'data_quality':{'status':status,'unique_active_students':audience if governance.is_disclosure_eligible(status) else None}}
        else:
            brief=self._decision_brief(actor,i,academic_period_id=academic_period_id,
                academic_unit_id=academic_unit_id,cohort_id=cohort_id,offering_id=offering_id)
        return brief
    def _legacy_view(self,i,brief):
        # Only release a known metric if its EXACT cell passed all of the
        # contributor, integrity, tenant, hierarchy and peer checks.  Never
        # copy a raw counter or an untrusted source into a legacy response.
        metrics=brief['metrics']; visible=lambda key: governance.is_metric_available(metrics[key]['status'])
        # Read no second raw projection: mismatched snapshots under concurrent
        # writes could yield a protected rate with an unprotected counter.
        denominator=lambda key: metrics[key]['denominator'] if visible(key) else None
        return {'institution_id':i,'scope':brief['scope'],
            'population':{'active_enrollments':brief['data_quality']['unique_active_students'],
                          'offerings':None},
            'teaching':{
                'sessions_total':denominator('teaching.completion_rate'),
                'sessions_completed':None,
                'completion_rate':metrics['teaching.completion_rate']['value'],
                'topics_total':denominator('teaching.syllabus_coverage_rate'),
                'topics_taught':None,
                'syllabus_coverage_rate':metrics['teaching.syllabus_coverage_rate']['value']},
            'attendance':{'records':metrics['attendance.attendance_rate']['denominator'],
                'present':None,'late':None,'absent':None,'justified':None,
                'attendance_rate':metrics['attendance.attendance_rate']['value'],
                'absence_rate':None},
            'assignments':{'assignments':None,
                'submission_opportunities':metrics['assignments.submission_rate']['denominator'],
                'submitted':None,'submission_rate':metrics['assignments.submission_rate']['value']},
            'results':{'complete_results':metrics['results.pass_rate']['denominator'],
                'passed':None,'pass_rate':metrics['results.pass_rate']['value']},
            'privacy':{'contract_version':3,'status':brief['data_quality']['status'],
                'legacy_raw_counters_suppressed':True,
                'historical_results_non_authoritative':True}}
    @transactional
    def dashboard(self,actor,i,*,academic_period_id=None,cohort_id=None,offering_id=None):
        data=self._legacy_governed(actor,i,academic_period_id=academic_period_id,
                                   cohort_id=cohort_id,offering_id=offering_id)
        self._audit_dashboard_view(actor,i,data)
        return data
    def _audit_dashboard_view(self,actor,i,data):
        if self.audit:self.audit.write(actor_id=actor,action='institutional_analytics.dashboard.viewed',
            entity_type='institution',entity_id=i,metadata={'scope':data['scope'],'contract_version':3})
    @transactional
    def signals(self,actor,i,*,academic_period_id=None,cohort_id=None,offering_id=None):
        brief=self._governed_brief(actor,i,academic_period_id=academic_period_id,cohort_id=cohort_id,offering_id=offering_id)
        data=self._legacy_view(i,brief)
        self._audit_dashboard_view(actor,i,data)
        return governance.watch_signals(data,offering_id or cohort_id or i,
                                        governance.under_observed_metrics(brief['metrics']))
    @transactional
    def unit_dashboard(self,actor,i,unit_id,*,academic_period_id=None):
        return self._legacy_governed(actor,i,academic_period_id=academic_period_id,
                                     academic_unit_id=unit_id)
    def _snapshot_scope(self,actor,i,*,scope_type,scope_id=None,academic_period_id=None):
        ensure_valid_snapshot_scope(scope_type,scope_id)
        kw={'academic_period_id':academic_period_id}
        if scope_type!='institution':kw[{'academic_unit':'academic_unit_id',
                       'cohort':'cohort_id','offering':'offering_id'}[scope_type]]=scope_id
        # Validate identity and faculty/teacher membership on *every* archival
        # operation, not just at capture. No wildcard history for scoped data.
        self._legacy_governed(actor,i,**kw)
        return kw
    @transactional
    def capture_snapshot(self,actor,i,*,academic_period_id=None,academic_unit_id=None,cohort_id=None,offering_id=None):
        member=self.queries.authorize(actor,i,offering_id)
        if not may_somewhere(member,P.ANALYTICS_ARCHIVE):
            raise PermissionError('institutional_analytics_auditor_read_only')
        scope_type,scope_id=snapshot_scope(academic_unit_id,cohort_id,offering_id)
        self._snapshot_scope(actor,i,scope_type=scope_type,scope_id=scope_id,academic_period_id=academic_period_id)
        payload=self._legacy_governed(actor,i,academic_period_id=academic_period_id,
                 academic_unit_id=academic_unit_id,cohort_id=cohort_id,offering_id=offering_id)
        kw={'academic_period_id':academic_period_id,'academic_unit_id':academic_unit_id,
            'cohort_id':cohort_id,'offering_id':offering_id}
        nonce=secrets.token_hex(self.ARCHIVE_NONCE_BYTES)
        public_canonical=json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=False)
        secret=self.queries.archive_secret()
        content_proof=hmac.new(secret.encode(),
            ('edunova:institutional-archive:v5:'+i+':'+nonce+':'+public_canonical).encode(),
            sha256).hexdigest()
        proof={'version':self.ARCHIVE_CONTRACT_VERSION,'nonce':nonce,'membership_hmac':self.queries.archive_proof(i,kw,nonce),
               'payload_hmac':content_proof}
        snap=self.repo.save_immutable_snapshot(i,payload,scope_type,scope_id,academic_period_id,
            metric_contract_version=self.ARCHIVE_CONTRACT_VERSION,private_proof=proof)
        if self.audit:self.audit.write(actor_id=actor,action='institutional_analytics.snapshot.created',
            entity_type=scope_type,entity_id=scope_id or i,metadata={'snapshot_id':snap['id'],'contract_version':self.ARCHIVE_CONTRACT_VERSION})
        return snap
    @transactional
    def history(self,actor,i,*,scope_type,scope_id=None,academic_period_id=None,limit=50):
        kw=self._snapshot_scope(actor,i,scope_type=scope_type,scope_id=scope_id,
                                academic_period_id=academic_period_id)
        current=self._legacy_governed(actor,i,**kw)
        permitted=governance.is_disclosure_eligible(current['privacy']['status'])
        items=self.repo.list_snapshots(i,scope_type,scope_id,academic_period_id,limit)
        earliest=self.repo.first_snapshot_id(i,scope_type,scope_id)
        out=[]
        for index,item in enumerate(items):
            item=dict(item)
            proof=(item.get('payload') or {}).get('_internal_archive_proof')
            verified=governance.archive_proof_is_well_formed(item,proof)
            if verified:
                read_kw=dict(kw)
                read_kw['academic_period_id']=item['academic_period_id']
                try:
                    public={k:v for k,v in item['payload'].items()
                            if k!='_internal_archive_proof'}
                    canonical=json.dumps(public,sort_keys=True,separators=(',',':'),ensure_ascii=False)
                    expected=hmac.new(self.queries.archive_secret().encode(),
                        ('edunova:institutional-archive:v5:'+i+':'+proof['nonce']+':'+canonical).encode(),
                        sha256).hexdigest()
                    verified=(hmac.compare_digest(proof['membership_hmac'],
                        self.queries.archive_proof(i,read_kw,proof['nonce'])) and
                        hmac.compare_digest(proof['payload_hmac'],expected))
                except RuntimeError:
                    verified=False  # missing/rotated signing configuration: fail closed
            status=governance.archive_release_status(item,permitted,verified,earliest)
            # Internal HMAC/nonce must never be returned even on the happy path.
            item.pop('stored_integrity_ok',None)
            if governance.is_releasable_archive(status):
                item['payload']={k:v for k,v in item['payload'].items()
                                 if k!='_internal_archive_proof'}
            else:
                item['payload']=None
                item['content_sha256']=None
            item['privacy_status']=status
            out.append(item)
        return tuple(out)
    @transactional
    def compare_snapshots(self,actor,i,*,scope_type,scope_id=None,academic_period_id=None):
        xs=self.history(actor,i,scope_type=scope_type,scope_id=scope_id,
                        academic_period_id=academic_period_id,limit=self.MIN_SNAPSHOTS_TO_COMPARE)
        if len(xs)<self.MIN_SNAPSHOTS_TO_COMPARE:return {'available':False,'reason':'at_least_two_snapshots_required','items':list(xs)}
        current,previous=xs[0],xs[1]
        if not current['payload'] or not previous['payload']:
            return {'available':False,'reason':'unverified_or_privacy_suppressed_snapshots',
                    'items':[{'id':x['id'],'privacy_status':x['privacy_status']} for x in xs]}
        paths=(('attendance','attendance_rate'),('assignments','submission_rate'),
               ('results','pass_rate'),('teaching','completion_rate'),('teaching','syllabus_coverage_rate'))
        deltas={}
        for section,name in paths:
            old=previous['payload'][section][name];new=current['payload'][section][name]
            deltas[f'{section}.{name}']={'previous':old,'current':new,
                'delta':governance.rate_delta(old,new)}
        return {'available':True,'previous_snapshot_id':previous['id'],
                'current_snapshot_id':current['id'],'deltas':deltas}
    @transactional
    def pedagogical_intelligence(self,actor,i,*,academic_period_id=None,cohort_id=None,offering_id=None):
        # The Lot-27 pedagogical aggregator joins attempt results by course
        # without a complete enrolled-learner/provenance contract.  Suppress
        # those legacy cells rather than claiming their tenant safety.
        self._legacy_governed(actor,i,academic_period_id=academic_period_id,
                              cohort_id=cohort_id,offering_id=offering_id)
        return {'assessment':{'attempts':None,'average_percent':None,'pass_rate':None,'by_bloom':{}},
            'knowledge_graph':{'published_concepts':None,'published_relations':None,'courses_covered':None},
            'interpretation':{'weakest_bloom_levels':[],
                'explanation':'Agrégats historiques non certifiés pour ce périmètre; utiliser les indicateurs gouvernés.',
                'automatic_judgement':False},'privacy':{'status':'unverified_legacy_lineage'}}
    @transactional
    def executive_report(self,actor,i,*,academic_period_id=None,academic_unit_id=None,cohort_id=None,offering_id=None):
        self.queries.authorize(actor,i,offering_id,P.ANALYTICS_REPORTS)
        base=self._legacy_governed(actor,i,academic_period_id=academic_period_id,
                                   academic_unit_id=academic_unit_id,cohort_id=cohort_id,offering_id=offering_id)
        # Never call raw legacy pedagogical aggregation, even via the unit path.
        pedagogy={'assessment':{'attempts':None,'average_percent':None,'pass_rate':None,'by_bloom':{}},
            'knowledge_graph':{'published_concepts':None,'published_relations':None,'courses_covered':None},
            'interpretation':{'weakest_bloom_levels':[], 'automatic_judgement':False,
                'explanation':'Source pedagogique historique non certifiee'},
            'privacy':{'status':'unverified_legacy_lineage'}}
        signals=[] if academic_unit_id else self.signals(actor,i,academic_period_id=academic_period_id,
                                                        cohort_id=cohort_id,offering_id=offering_id)
        return {'contract_version':3,'generated_from':'governed_institutional_sources_only',
            'scope':base['scope'],'kpis':{k:base[k] for k in ('population','teaching','attendance','assignments','results')},
            'pedagogical_intelligence':pedagogy,
            'signals':[{'kind':x.kind.value,'severity':x.severity.value,'title':x.title,
                        'explanation':x.explanation,'evidence':list(x.evidence)} for x in signals],
            'privacy':{'personal_tutor':False,'private_documents':False,
                       'private_study_activity':False,'individual_answers':False},
            'disclosure':base['privacy']}
    @transactional
    def decision_brief(self,actor,i,**scope):
        self.queries.authorize(actor,i,scope.get('offering_id'),P.ANALYTICS_REPORTS)
        return self._decision_brief(actor,i,**scope)
    def _decision_brief(self,actor,i,*,academic_period_id=None,academic_unit_id=None,cohort_id=None,offering_id=None):
        """Non-authoritative, privacy-governed institutional observatory v1."""
        self.queries.intelligence_scope(actor,i,academic_period_id=academic_period_id,
            academic_unit_id=academic_unit_id,cohort_id=cohort_id,offering_id=offering_id)
        if academic_unit_id:
            data=self.repo.snapshot_for_unit(i,academic_unit_id,academic_period_id,governed=True)
        else:
            data=self.repo.snapshot(i,academic_period_id,cohort_id,offering_id,governed=True)
        audience=self.repo.distinct_active_students(i,academic_period_id,cohort_id,offering_id,academic_unit_id)
        metrics=self.queries.governed_metrics(data,audience)
        hierarchy_safe=self.queries.nested_scope_disclosure_safe(i,audience,
            academic_period_id=academic_period_id,academic_unit_id=academic_unit_id,
            cohort_id=cohort_id,offering_id=offering_id)
        # Static peer-cohort suppression complements the parent/child guard:
        # two otherwise releasable, overlapping cohorts can differ by only
        # one student even when both have large parent complements.
        overlap_safe=True
        if hierarchy_safe and governance.population_is_disclosable(audience) and any(
                (academic_unit_id,cohort_id,offering_id)):
            overlap_safe=not self.repo.overlapping_cohort_disclosure_risk(i,
                academic_period_id,cohort_id,offering_id,academic_unit_id)
        if not hierarchy_safe:
            self.queries.suppress_nested_metrics(metrics)
        elif not overlap_safe:
            self.queries.suppress_nested_metrics(metrics,'suppressed_overlapping_scope')
        scope={'academic_period_id':academic_period_id,'academic_unit_id':academic_unit_id,
               'cohort_id':cohort_id,'offering_id':offering_id}
        temporal_safe=True
        if hierarchy_safe and overlap_safe and governance.population_is_disclosable(audience):
            temporal_safe=self.queries.temporal_release_safe(i,scope,metrics)
            if not temporal_safe:
                self.queries.suppress_nested_metrics(metrics,'temporal_disclosure_suppressed')
        findings=governance.review_findings(metrics)
        scope={'academic_period_id':academic_period_id,'academic_unit_id':academic_unit_id,
               'cohort_id':cohort_id,'offering_id':offering_id}
        if self.audit:self.audit.write(actor_id=actor,action='institutional_intelligence.brief.viewed',
            entity_type='institution',entity_id=i,metadata={'scope':scope,'contract_version':1})
        status=governance.disclosure_status(audience,hierarchy_safe,overlap_safe,temporal_safe)
        return {'contract_version':1,'institution_id':i,'scope':scope,
            'data_quality':{'unique_active_students':audience if governance.is_disclosure_eligible(status) else None,
                            'minimum_disclosure_population':self.MIN_DISCLOSURE_STUDENTS,
                            'minimum_safe_complement_population':self.MIN_SAFE_COMPLEMENT_STUDENTS,
                            'status':status,
                            'limitations':['rates are observational, not causal',
                              'small hierarchical complements and small peer-cohort differences are suppressed; per-scope temporal commitments prevent changed live re-publication but cross-scope inference remains a disclosure risk',
                              'population reach is not proof of complete capture of all eligible events',
                              'completeness varies by source; validated results only for gradebook',
                              'non-authoritative; no jury, gradebook or student case is modified']},
            'metrics':metrics,'findings':findings,
            'policy':{'automatic_decision':False,'individual_level':False,
                      'student_identity_exposed':False,'private_learning_data_used':False}}
    @transactional
    def executive_readout(self,actor,i,*,academic_period_id=None,academic_unit_id=None,
                          cohort_id=None,offering_id=None):
        """Actionable but non-authoritative view over ALREADY governed brief data.

        No extra raw query, student identifier, or rate from suppressed cells.
        Recommendations are procedural, not inferences about individual learners.
        """
        self.queries.authorize(actor,i,offering_id,P.ANALYTICS_REPORTS)
        brief=self._decision_brief(actor,i,academic_period_id=academic_period_id,
            academic_unit_id=academic_unit_id,cohort_id=cohort_id,offering_id=offering_id)
        indicators=[]; priorities=[]
        signalled={f['metric']:f for f in brief['findings']}
        for key,metric in brief['metrics'].items():
            item={'metric':key,'status':metric['status'],
                  'observed_percent':metric['value'] if governance.is_metric_available(metric['status']) else None,
                  'population_reach_status':metric['population_reach']['status'],
                  'source_contract':metric['source_contract'],
                  'source_lineage_version':metric['source_lineage_version'],
                  'source_fingerprint_sha256':metric['source_fingerprint_sha256']}
            indicators.append(item)
            if key in signalled and governance.is_metric_available(metric['status']):
                priorities.append({'metric':key,'priority':'review',
                    'observed_percent':metric['value'],
                    'recommended_action':self.EXECUTIVE_ACTIONS[key],
                    'requires_human_review':True})
        missing=sum(not governance.is_metric_available(x['status']) for x in indicators)
        result={'contract_version':1,'institution_id':i,'scope':brief['scope'],
                'quality':{'status':brief['data_quality']['status'],
                    'metric_count':len(indicators),'unavailable_metric_count':missing,
                    'all_indicators_available':missing==0},
                'indicators':indicators,'priorities':priorities,
                'policy':{'decision_support_only':True,'automatic_decision':False,
                          'direct_student_identifiers_exposed':False,
                          'cross_scope_privacy_not_certified':True}}
        if self.audit:self.audit.write(actor_id=actor,action='institutional_intelligence.executive_readout.viewed',
            entity_type='institution',entity_id=i,
            metadata={'scope':brief['scope'],'contract_version':1})
        return result
    @transactional
    def compare_period_briefs(self,actor,i,*,previous_period_id,current_period_id,academic_unit_id=None):
        """Period-over-period institutional signal, never a student-level diff.

        This intentionally refuses overlapping learner populations or tiny
        groups: naïve subtraction of two released aggregates can expose one
        person's result. Same unit and same metric definition are mandatory.
        This is conservative disclosure control, not formal differential privacy.
        """
        self.queries.authorize(actor,i,None,P.ANALYTICS_REPORTS)
        ensure_distinct_periods(previous_period_id,current_period_id)
        for pid in (previous_period_id,current_period_id):
            self.queries.intelligence_scope(actor,i,academic_period_id=pid,academic_unit_id=academic_unit_id)
        previous_period=self.campus.period(i,previous_period_id)
        current_period=self.campus.period(i,current_period_id)
        ensure_comparable_periods(previous_period,current_period)
        old=self._decision_brief(actor,i,academic_period_id=previous_period_id,
            academic_unit_id=academic_unit_id)
        new=self._decision_brief(actor,i,academic_period_id=current_period_id,
            academic_unit_id=academic_unit_id)
        overlap=self.repo.period_population_overlap(i,previous_period_id,current_period_id,
            academic_unit_id)
        # Counts below 3 are withheld by decision_brief; comparative disclosure
        # is subject to the STRICTER floor of 5, including at either side.
        safe=governance.period_comparison_is_safe(old['data_quality']['unique_active_students'],
            new['data_quality']['unique_active_students'],overlap)
        out={}
        for key in self.INTELLIGENCE_METRICS:
            a=old['metrics'][key];b=new['metrics'][key]
            comparable=governance.metrics_are_comparable(key,safe,a,b)
            out[key]={'previous':a['value'] if comparable else None,
                      'current':b['value'] if comparable else None,
                      'delta_percentage_points':governance.rate_delta(a['value'],b['value']) if comparable else None,
                      'status':'comparable' if comparable else
                         ('privacy_suppressed' if not safe else 'source_unavailable_or_version_mismatch'),
                      'definition_version':a['definition_version'],
                      'source_contract':a['source_contract'],
                      'source_lineage_version':a['source_lineage_version']}
        scope={'academic_unit_id':academic_unit_id,'previous_period_id':previous_period_id,
               'current_period_id':current_period_id}
        if self.audit:self.audit.write(actor_id=actor,
            action='institutional_intelligence.period_comparison.viewed',
            entity_type='institution',entity_id=i,metadata={'scope':scope,'contract_version':1})
        return {'contract_version':1,'institution_id':i,'scope':scope,
            'comparison_policy':{'minimum_distinct_students_per_period':self.MIN_PERIOD_COMPARISON_STUDENTS,
                'requires_disjoint_learner_populations':True,
                'data_release':'eligible' if safe else 'privacy_suppressed',
                'minimum_reach_percent_for_student_observation_comparisons':self.MIN_COMPARABLE_REACH_PERCENT,
                'automatic_decision':False,'student_identity_exposed':False,
                'caveat':'Not causal; disjoint periods and k-threshold do not prove anonymity against repeated overlapping queries.'},
            'metrics':out}
    @transactional
    def export_csv(self,actor,i,*,academic_period_id=None,academic_unit_id=None,cohort_id=None,offering_id=None):
        self.queries.authorize(actor,i,offering_id,P.ANALYTICS_EXPORT)
        import csv,io
        # No separate legacy raw-query route: same privacy decision as JSON.
        d=self._legacy_governed(actor,i,academic_period_id=academic_period_id,
                               academic_unit_id=academic_unit_id,cohort_id=cohort_id,offering_id=offering_id)
        rows=[('section','metric','value')]
        for section in ('population','teaching','attendance','assignments','results'):
            for key,value in d[section].items():
                rows.append((section,key,'' if value is None else value))
        out=io.StringIO();csv.writer(out).writerows(rows);return out.getvalue()
