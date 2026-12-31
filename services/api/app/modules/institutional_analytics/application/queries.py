"""Read side of institutional_analytics: never writes."""
from __future__ import annotations
from app.modules.access_control.application.contracts import Permission as P, may_somewhere, only_in_own_courses, units_of
from app.modules.institutional_analytics.domain import governance
from app.modules.institutional_analytics.domain.governance import InstitutionalAnalyticsPolicy
import json
import os
import secrets
import hmac
from hashlib import sha256
from app.modules.institutional_analytics.application.ports import CampusAccess
from app.modules.institutional_analytics.domain.model import *
from app.modules.institutional_analytics.domain.policies import (
    ensure_cohort_in_period, ensure_offering_in_intelligence_scope, ensure_single_intelligence_axis)


class InstitutionalAnalyticsQueries(InstitutionalAnalyticsPolicy):
    def __init__(self,repo,campus:CampusAccess,teaching,audit=None):self.repo=repo;self.campus=campus;self.teaching=teaching;self.audit=audit
    def authorize(self,actor,i,offering_id=None,permission=P.ANALYTICS_VIEW):
        m=self.campus.active_member(i,actor)
        if not m or not may_somewhere(m,permission):raise PermissionError('institutional_analytics_staff_required')
        if self.own_courses_only(m,permission):
            if not offering_id:raise PermissionError('institutional_analytics_teacher_scope_required')
            a=self.teaching.assignment(offering_id,actor)
            if not a or not a.active:raise PermissionError('institutional_analytics_teacher_scope_denied')
        return m
    @staticmethod
    def own_courses_only(member,permission=P.ANALYTICS_VIEW):
        return only_in_own_courses(member,permission)
    def definitions(self,actor,i):self.authorize(actor,i);return METRICS
    def temporal_release_safe(self,i,scope,metrics):
        """Lock the FIRST sensitive publication in a persistent institution scope.

        Later reads are allowed only for an identical aggregate AND membership.
        Fail closed on missing server secret, uninitialized ledger, or integrity
        problems; this is a per-scope temporal guard, not differential privacy.
        """
        if not any(governance.is_metric_available(metrics[key]['status']) for key in self.STUDENT_METRICS):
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
        if self.own_courses_only(m):
            raise PermissionError('institutional_intelligence_decision_staff_required')
        ensure_single_intelligence_axis(academic_unit_id,offering_id,cohort_id)
        if academic_period_id and not self.campus.period(i,academic_period_id):
            raise ValueError('institutional_intelligence_period_not_found')
        if academic_unit_id:
            unit=self.campus.unit(i,academic_unit_id)
            if not unit or not unit.active:raise ValueError('institutional_intelligence_unit_not_found')
        if cohort_id:
            co=self.campus.cohort(i,cohort_id)
            if not co or not co.active:raise ValueError('institutional_intelligence_cohort_not_found')
            ensure_cohort_in_period(co,academic_period_id)
        if offering_id:
            off=self.teaching.offering(i,offering_id)
            if not off:raise ValueError('institutional_intelligence_offering_not_found')
            ensure_offering_in_intelligence_scope(off,academic_period_id,cohort_id)
        units=units_of(m,P.ANALYTICS_VIEW)
        if units is not None:
            # Nobody limited to some units may ask for a parent or a sibling.
            if not academic_unit_id:
                raise PermissionError('institutional_intelligence_faculty_unit_required')
            if academic_unit_id not in units:raise PermissionError('institutional_intelligence_unit_scope_denied')
        return m
    governed_metrics=staticmethod(governance.governed_metrics)
    suppress_nested_metrics=staticmethod(governance.suppress_nested_metrics)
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
        return governance.complement_is_safe(parent_count,audience)
