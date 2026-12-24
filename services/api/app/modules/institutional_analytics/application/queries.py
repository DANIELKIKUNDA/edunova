"""Read side of institutional_analytics: never writes."""
from __future__ import annotations
from app.modules.institutional_analytics.application.policy import InstitutionalAnalyticsPolicy
import json
import os
import secrets
import hmac
from hashlib import sha256
from math import isfinite
from app.modules.campus.application.contracts import MemberRole
from app.modules.institutional_analytics.application.ports import CampusAccess
from app.modules.institutional_analytics.domain.model import *


class InstitutionalAnalyticsQueries(InstitutionalAnalyticsPolicy):
    def __init__(self,repo,campus:CampusAccess,teaching,audit=None):self.repo=repo;self.campus=campus;self.teaching=teaching;self.audit=audit
    def authorize(self,actor,i,offering_id=None):
        m=self.campus.active_member(i,actor)
        if not m or m.role not in self.STAFF:raise PermissionError('institutional_analytics_staff_required')
        if m.role==MemberRole.TEACHER:
            if not offering_id:raise PermissionError('institutional_analytics_teacher_scope_required')
            a=self.teaching.assignment(offering_id,actor)
            if not a or not a.active:raise PermissionError('institutional_analytics_teacher_scope_denied')
        return m
    def definitions(self,actor,i):self.authorize(actor,i);return METRICS
    def temporal_release_safe(self,i,scope,metrics):
        """Lock the FIRST sensitive publication in a persistent institution scope.

        Later reads are allowed only for an identical aggregate AND membership.
        Fail closed on missing server secret, uninitialized ledger, or integrity
        problems; this is a per-scope temporal guard, not differential privacy.
        """
        if not any(metrics[key]['status']=='available' for key in self.STUDENT_METRICS):
            # With no student-level aggregated metric published, a new metric
            # may become eligible in future. Nothing sensitive was released.
            return True
        # An omitted academic period must not create an alternative commitment
        # for the exact same offering/cohort. These are immutable bound scopes.
        scope=dict(scope)
        if not scope.get('academic_period_id'):
            off_id=scope.get('offering_id')
            co_id=scope.get('cohort_id')
            if off_id:
                off=self.teaching.offering(i,off_id)
                if not off:return False
                scope['academic_period_id']=off.academic_period_id
            elif co_id:
                cohort=self.campus.cohort(i,co_id)
                if not cohort:return False
                scope['academic_period_id']=cohort.academic_period_id
        try:
            return self.repo.check_or_lock_live_release(i,scope,
                {k:{'status':v['status'],'value':v['value'],
                    'denominator':v['denominator'],
                    'source_contract':v['source_contract'],
                    'source_lineage_version':v['source_lineage_version']}
                 for k,v in metrics.items()},self.archive_secret())
        except (RuntimeError, ValueError):
            return False  # missing migration or damaged ledger: no publication
    @staticmethod
    def archive_secret():
        # No predictable fallback. JWT_SECRET is already mandatory in production.
        key=os.getenv('INSTITUTIONAL_ANALYTICS_HMAC_SECRET') or os.getenv('JWT_SECRET')
        if not key or len(key)<32:
            raise RuntimeError('institutional_analytics_archive_secret_not_configured')
        return key
    def archive_proof(self,i,kw,nonce):
        return self.repo.population_membership_proof(i,
            period_id=kw.get('academic_period_id'),
            academic_unit_id=kw.get('academic_unit_id'),
            cohort_id=kw.get('cohort_id'),offering_id=kw.get('offering_id'),
            nonce=nonce,secret=self.archive_secret())
    def intelligence_scope(self,actor,i,*,academic_period_id=None,academic_unit_id=None,cohort_id=None,offering_id=None):
        m=self.authorize(actor,i,offering_id)
        if m.role not in self.INTELLIGENCE_ROLES:
            raise PermissionError('institutional_intelligence_decision_staff_required')
        if academic_unit_id and (offering_id or cohort_id):
            raise ValueError('institutional_intelligence_ambiguous_scope')
        if academic_period_id and not self.campus.period(i,academic_period_id):
            raise ValueError('institutional_intelligence_period_not_found')
        if academic_unit_id:
            unit=self.campus.unit(i,academic_unit_id)
            if not unit or not unit.active:raise ValueError('institutional_intelligence_unit_not_found')
        if cohort_id:
            co=self.campus.cohort(i,cohort_id)
            if not co or not co.active:raise ValueError('institutional_intelligence_cohort_not_found')
            if academic_period_id and co.academic_period_id!=academic_period_id:
                raise ValueError('institutional_intelligence_scope_mismatch')
        if offering_id:
            off=self.teaching.offering(i,offering_id)
            if not off:raise ValueError('institutional_intelligence_offering_not_found')
            if (academic_period_id and off.academic_period_id!=academic_period_id or
                cohort_id and off.cohort_id!=cohort_id):
                raise ValueError('institutional_intelligence_scope_mismatch')
        if m.role==MemberRole.FACULTY_ADMIN:
            if not m.unit_id or not academic_unit_id:
                raise PermissionError('institutional_intelligence_faculty_unit_required')
            # A unit administrator cannot request its parent or a sibling subtree.
            cur=academic_unit_id; seen=set()
            while cur and cur not in seen and cur!=m.unit_id:
                seen.add(cur)
                node=self.campus.unit(i,cur)
                cur=node.parent_id if node and node.active else None
            if cur!=m.unit_id:raise PermissionError('institutional_intelligence_unit_scope_denied')
        return m
    @staticmethod
    def governed_metrics(data,unique_students):
        enough=isinstance(unique_students,int) and not isinstance(unique_students,bool) and unique_students>=InstitutionalAnalyticsPolicy.MIN_DISCLOSURE_STUDENTS
        metrics={}
        provenance=data.get('_metric_contributors',{})
        if not isinstance(provenance,dict):provenance={}
        integrity=data.get('_source_integrity',{})
        if not isinstance(integrity,dict):integrity={}
        for name,(section,metric,denominator) in InstitutionalAnalyticsPolicy.INTELLIGENCE_METRICS.items():
            group=data.get(section,{})
            if not isinstance(group,dict):group={}
            count=group.get(denominator)
            contributors=provenance.get(name)
            safe_contributors=(type(contributors) is int and contributors>=3 and
                type(unique_students) is int and contributors<=unique_students) if name in InstitutionalAnalyticsPolicy.STUDENT_METRICS else True
            source_valid=(integrity.get(name) is True if name in InstitutionalAnalyticsPolicy.REACH_METRICS else integrity.get(name,True) is True)
            value=group.get(metric)
            number_valid=(type(value) in (int,float) and isfinite(value) and 0<=value<=100)
            released=bool(enough and type(count) is int and count>=3 and safe_contributors and number_valid and source_valid)
            suppressed=not enough or type(count) is not int or count<3 or not safe_contributors
            source_contract=InstitutionalAnalyticsPolicy.SOURCE_CONTRACTS[section]
            # Participation reach is NOT completeness of all expected events.
            # It measures how much of the enrolled population contributed at
            # least one *eligible* observation, without revealing small cells.
            reach=(round(contributors/unique_students*100,2) if released and name in InstitutionalAnalyticsPolicy.REACH_METRICS else None)
            reach_status=('sufficient_observed_population' if reach is not None and
                reach>=InstitutionalAnalyticsPolicy.MIN_COMPARABLE_REACH_PERCENT else
                'limited_observed_population' if reach is not None else 'not_estimated')
            # A public-release fingerprint contains only already-disclosable
            # aggregates and a versioned contract (never student identifiers).
            digest=(sha256(json.dumps({'metric':name,'value':value,
                    'denominator':count,'scope':data.get('scope'),
                    'institution_id':data.get('institution_id'),
                    'source_contract':source_contract,
                    'source_lineage_version':InstitutionalAnalyticsPolicy.SOURCE_LINEAGE_VERSION},
                    sort_keys=True,separators=(',',':')).encode()).hexdigest() if released else None)
            metrics[name]={
                'value':value if released else None,
                'denominator':count if released else None,
                'status':'available' if released else ('suppressed_small_population' if suppressed else 'unavailable_or_untrusted_source'),
                'definition_version':1,
                'source_contract':source_contract,
                'source_lineage_version':InstitutionalAnalyticsPolicy.SOURCE_LINEAGE_VERSION,
                'source_fingerprint_sha256':digest,
                'population_reach':{'percent':reach,'status':reach_status,
                    'definition':'distinct eligible observed learners / distinct active learners' if name in InstitutionalAnalyticsPolicy.REACH_METRICS else 'not_estimated_for_this_source'},
            }
        return metrics
    def nested_scope_disclosure_safe(self,i,audience,*,academic_period_id=None,
            academic_unit_id=None,cohort_id=None,offering_id=None):
        """Protect a small *complement* when releasing nested, overlapping views.

        E.g. a parent institution with 4 learners and a cohort with 3:
        subtracting two public aggregations could reveal the fourth learner's
        contribution. This guard releases no metric/count/fingerprint for the
        nested scope in that case. This is a local hierarchical safeguard, NOT
        a guarantee against arbitrary cross-query inference or updates over time.
        """
        if not any((academic_unit_id,cohort_id,offering_id)):
            return True
        parent_period_id=academic_period_id
        if parent_period_id is None and offering_id:
            off=self.teaching.offering(i,offering_id)
            if not off: return False
            parent_period_id=off.academic_period_id
        if parent_period_id is None and cohort_id:
            co=self.campus.cohort(i,cohort_id)
            if not co: return False
            parent_period_id=co.academic_period_id
        parent_count=self.repo.distinct_active_students(i,parent_period_id)
        if type(parent_count) is not int or parent_count<audience:
            return False
        difference=parent_count-audience
        return difference==0 or difference>=self.MIN_SAFE_COMPLEMENT_STUDENTS
    @staticmethod
    def suppress_nested_metrics(metrics,reason="suppressed_nested_difference"):
        # No value, denominator, population coverage or fingerprint may survive.
        for entry in metrics.values():
            entry['value']=None
            entry['denominator']=None
            entry['source_fingerprint_sha256']=None
            entry['status']=reason
            entry['population_reach']['percent']=None
            entry['population_reach']['status']='not_estimated'
        return metrics
