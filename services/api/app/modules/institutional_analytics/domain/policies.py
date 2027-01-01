"""Scope and comparison rules of institutional analytics.

Offerings and periods are passed in as read from their own contexts.
"""

SNAPSHOT_SCOPES = {'institution', 'academic_unit', 'cohort', 'offering'}


def _offering_outside_scope(offering, academic_period_id, cohort_id):
    return bool(academic_period_id and offering.academic_period_id != academic_period_id
                or cohort_id and offering.cohort_id != cohort_id)


def ensure_offering_in_dashboard_scope(offering, academic_period_id, cohort_id):
    """A teacher's offering must belong to the period and cohort asked for."""
    if _offering_outside_scope(offering, academic_period_id, cohort_id):
        raise ValueError('institutional_analytics_scope_mismatch')


def ensure_single_intelligence_axis(academic_unit_id, offering_id, cohort_id):
    if academic_unit_id and (offering_id or cohort_id):
        raise ValueError('institutional_intelligence_ambiguous_scope')


def ensure_cohort_in_period(cohort, academic_period_id):
    if academic_period_id and cohort.academic_period_id != academic_period_id:
        raise ValueError('institutional_intelligence_scope_mismatch')


def ensure_offering_in_intelligence_scope(offering, academic_period_id, cohort_id):
    if _offering_outside_scope(offering, academic_period_id, cohort_id):
        raise ValueError('institutional_intelligence_scope_mismatch')


def ensure_valid_snapshot_scope(scope_type, scope_id):
    """The institution has no identifier; every narrower scope needs one."""
    if (scope_type not in SNAPSHOT_SCOPES or (scope_type != 'institution' and not scope_id)
            or (scope_type == 'institution' and scope_id)):
        raise ValueError('institutional_analytics_invalid_snapshot_scope')


def snapshot_scope(academic_unit_id, cohort_id, offering_id):
    """Return the single (scope type, identifier) that a capture is bound to."""
    selected = [('academic_unit', academic_unit_id), ('cohort', cohort_id), ('offering', offering_id)]
    chosen = [x for x in selected if x[1] is not None]
    if len(chosen) > 1:
        raise ValueError('institutional_analytics_ambiguous_snapshot_scope')
    return chosen[0] if chosen else ('institution', None)


def ensure_distinct_periods(previous_period_id, current_period_id):
    if not previous_period_id or not current_period_id or previous_period_id == current_period_id:
        raise ValueError('institutional_intelligence_distinct_periods_required')


def ensure_comparable_periods(previous_period, current_period):
    """Active periods of the same kind, the first one ending before the second starts."""
    if (not previous_period.active or not current_period.active
            or previous_period.kind != current_period.kind
            or previous_period.ends_on >= current_period.starts_on):
        raise ValueError('institutional_intelligence_incomparable_periods')


def ensure_archive_proof(metric_contract_version, private_proof):
    """From contract v4 an archive must carry the proof of the population it covers."""
    if metric_contract_version >= 4 and not private_proof:
        raise ValueError('institutional_analytics_v4_proof_required')
