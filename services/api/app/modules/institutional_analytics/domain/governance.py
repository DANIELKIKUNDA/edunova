"""Who may read institutional figures, when a figure may be released, and what deserves review."""
import json
from hashlib import sha256
from math import isfinite

from app.modules.institutional_analytics.domain.model import InstitutionalSignal, SignalKind, SignalSeverity

MIN_RATE_PERCENT = 0
MAX_RATE_PERCENT = 100


# Status of a metric that passed every release check.
METRIC_AVAILABLE = 'available'
# Disclosure status of a scope whose figures may be shown.
DISCLOSURE_ELIGIBLE = 'eligible'
# The only archive status whose content is returned.
GOVERNED_ARCHIVE = 'governed_current_archive'


def is_metric_available(status):
    return status == METRIC_AVAILABLE


def is_disclosure_eligible(status):
    return status == DISCLOSURE_ELIGIBLE


def is_releasable_archive(status):
    return status == GOVERNED_ARCHIVE


class InstitutionalAnalyticsPolicy:
    STAFF={'owner','rector','admin','academic_admin','faculty_admin','teacher','auditor'}
    ARCHIVE_CONTRACT_VERSION=5
    ARCHIVE_NONCE_BYTES=24
    ARCHIVE_NONCE_HEX_LENGTH=48
    ARCHIVE_DIGEST_HEX_LENGTH=64
    MIN_SNAPSHOTS_TO_COMPARE=2
    INTELLIGENCE_ROLES={'owner','rector','admin',
                        'academic_admin','faculty_admin','auditor'}
    MIN_DISCLOSURE_STUDENTS=3
    MIN_DISCLOSURE_OBSERVATIONS=3
    MIN_PERIOD_COMPARISON_STUDENTS=5
    STUDENT_METRICS=frozenset({'attendance.attendance_rate',
        'assignments.submission_rate','results.pass_rate'})
    INTELLIGENCE_METRICS={
        'teaching.completion_rate':('teaching','completion_rate','sessions_total'),
        'teaching.syllabus_coverage_rate':('teaching','syllabus_coverage_rate','topics_total'),
        'attendance.attendance_rate':('attendance','attendance_rate','records'),
        'assignments.submission_rate':('assignments','submission_rate','submission_opportunities'),
        'results.pass_rate':('results','pass_rate','complete_results'),
    }
    SOURCE_CONTRACTS={
        'teaching':'institutional_teaching_sessions',
        'attendance':'closed_clear_attendance',
        'assignments':'eligible_assignment_submissions',
        'results':'published_validated_gradebook',
    }
    SOURCE_LINEAGE_VERSION=2
    MIN_COMPARABLE_REACH_PERCENT=80.0
    REACH_METRICS=frozenset({'attendance.attendance_rate','results.pass_rate'})
    MIN_SAFE_COMPLEMENT_STUDENTS=3
    EXECUTIVE_ACTIONS={
        'teaching.completion_rate': 'Vérifier avec la direction des études la réalisation des séances prévues.',
        'teaching.syllabus_coverage_rate': 'Examiner la progression des contenus avec les départements.',
        'attendance.attendance_rate': 'Examiner les modalités de suivi des présences sans cibler d’étudiant.',
        'assignments.submission_rate': 'Examiner les modalités institutionnelles de remise des travaux.',
        'results.pass_rate': 'Demander une revue pédagogique des évaluations publiées, sans décision automatique.',
    }
    # A governed rate under its floor calls for a human review (order is the reporting order).
    WATCH_THRESHOLDS={
        'attendance.attendance_rate':75,
        'assignments.submission_rate':70,
        'results.pass_rate':60,
        'teaching.completion_rate':70,
    }


P = InstitutionalAnalyticsPolicy

SIGNAL_TITLES = {
    'attendance.attendance_rate': (SignalKind.ATTENDANCE, 'Assiduité à surveiller'),
    'assignments.submission_rate': (SignalKind.SUBMISSION, 'Remises à surveiller'),
    'results.pass_rate': (SignalKind.PERFORMANCE, 'Résultats à examiner'),
    'teaching.completion_rate': (SignalKind.DELIVERY, 'Réalisation pédagogique à examiner'),
}


def is_scoped_to_own_offering(role):
    return role == 'teacher'


def is_scoped_to_own_unit(role):
    return role == 'faculty_admin'


def may_capture_archive(role):
    """The auditor may inspect governed analytics, never create a new archive."""
    return role != 'auditor'


def population_is_disclosable(audience):
    return audience >= P.MIN_DISCLOSURE_STUDENTS


def disclosure_status(audience, hierarchy_safe, overlap_safe, temporal_safe):
    return ('nested_difference_suppressed' if not hierarchy_safe else
            'overlapping_scope_suppressed' if not overlap_safe else
            'temporal_disclosure_suppressed' if not temporal_safe else
            DISCLOSURE_ELIGIBLE if population_is_disclosable(audience) else 'insufficient_population')


def complement_is_safe(parent_count, audience):
    """What the parent holds beyond the audience must be nobody, or enough people to stay anonymous."""
    if type(parent_count) is not int or parent_count < audience:
        return False
    difference = parent_count - audience
    return difference == 0 or difference >= P.MIN_SAFE_COMPLEMENT_STUDENTS


def governed_metrics(data,unique_students):
    enough=isinstance(unique_students,int) and not isinstance(unique_students,bool) and unique_students>=P.MIN_DISCLOSURE_STUDENTS
    metrics={}
    provenance=data.get('_metric_contributors',{})
    if not isinstance(provenance,dict):provenance={}
    integrity=data.get('_source_integrity',{})
    if not isinstance(integrity,dict):integrity={}
    for name,(section,metric,denominator) in P.INTELLIGENCE_METRICS.items():
        group=data.get(section,{})
        if not isinstance(group,dict):group={}
        count=group.get(denominator)
        contributors=provenance.get(name)
        safe_contributors=(type(contributors) is int and contributors>=P.MIN_DISCLOSURE_STUDENTS and
            type(unique_students) is int and contributors<=unique_students) if name in P.STUDENT_METRICS else True
        source_valid=(integrity.get(name) is True if name in P.REACH_METRICS else integrity.get(name,True) is True)
        value=group.get(metric)
        number_valid=(type(value) in (int,float) and isfinite(value) and MIN_RATE_PERCENT<=value<=MAX_RATE_PERCENT)
        released=bool(enough and type(count) is int and count>=P.MIN_DISCLOSURE_OBSERVATIONS and safe_contributors and number_valid and source_valid)
        suppressed=not enough or type(count) is not int or count<P.MIN_DISCLOSURE_OBSERVATIONS or not safe_contributors
        source_contract=P.SOURCE_CONTRACTS[section]
        # Participation reach is NOT completeness of all expected events.
        # It measures how much of the enrolled population contributed at
        # least one *eligible* observation, without revealing small cells.
        reach=(round(contributors/unique_students*100,2) if released and name in P.REACH_METRICS else None)
        reach_status=('sufficient_observed_population' if reach is not None and
            reach>=P.MIN_COMPARABLE_REACH_PERCENT else
            'limited_observed_population' if reach is not None else 'not_estimated')
        # A public-release fingerprint contains only already-disclosable
        # aggregates and a versioned contract (never student identifiers).
        digest=(sha256(json.dumps({'metric':name,'value':value,
                'denominator':count,'scope':data.get('scope'),
                'institution_id':data.get('institution_id'),
                'source_contract':source_contract,
                'source_lineage_version':P.SOURCE_LINEAGE_VERSION},
                sort_keys=True,separators=(',',':')).encode()).hexdigest() if released else None)
        metrics[name]={
            'value':value if released else None,
            'denominator':count if released else None,
            'status':METRIC_AVAILABLE if released else ('suppressed_small_population' if suppressed else 'unavailable_or_untrusted_source'),
            'definition_version':1,
            'source_contract':source_contract,
            'source_lineage_version':P.SOURCE_LINEAGE_VERSION,
            'source_fingerprint_sha256':digest,
            'population_reach':{'percent':reach,'status':reach_status,
                'definition':'distinct eligible observed learners / distinct active learners' if name in P.REACH_METRICS else 'not_estimated_for_this_source'},
        }
    return metrics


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


def _reach_sufficient(metric):
    return metric['population_reach']['status'] == 'sufficient_observed_population'


def _observed_enough(key, metric):
    """A participation-based rate says nothing when too few learners were observed."""
    return key not in P.REACH_METRICS or _reach_sufficient(metric)


def under_observed_metrics(metrics):
    return frozenset(key for key, metric in metrics.items() if not _observed_enough(key, metric))


def review_findings(metrics):
    findings = []
    for key, threshold in P.WATCH_THRESHOLDS.items():
        metric = metrics[key]
        if (is_metric_available(metric['status']) and metric['value'] < threshold and
                _observed_enough(key, metric)):
            findings.append({'metric': key, 'level': 'watch', 'observed': metric['value'],
                             'threshold': threshold, 'message': 'Vérification institutionnelle recommandée',
                             'automatic_decision': False})
    return findings


def watch_signals(data, subject_id, under_observed=frozenset()):
    out = []
    for key, threshold in P.WATCH_THRESHOLDS.items():
        section, field = key.split('.')
        kind, title = SIGNAL_TITLES[key]
        rate = data[section][field]
        if key not in under_observed and rate is not None and rate < threshold:
            out.append(InstitutionalSignal(kind, SignalSeverity.WATCH, 'scope', subject_id, title,
                                           f'Indicateur agrégé vérifié: {rate}%.',
                                           ('institutional analytics governed metric v3',)))
    return tuple(out)


def period_comparison_is_safe(previous_audience, current_audience, overlap):
    """Stricter floor than a single view, and no learner present in both periods."""
    return (isinstance(previous_audience, int) and
            previous_audience >= P.MIN_PERIOD_COMPARISON_STUDENTS and
            isinstance(current_audience, int) and
            current_audience >= P.MIN_PERIOD_COMPARISON_STUDENTS and
            overlap == 0)


def metrics_are_comparable(key, safe, previous, current):
    return (safe and is_metric_available(previous['status']) and is_metric_available(current['status']) and
            previous['definition_version'] == current['definition_version'] and
            previous['source_contract'] == current['source_contract'] and
            previous['source_lineage_version'] == current['source_lineage_version'] and
            (key not in P.REACH_METRICS or (_reach_sufficient(previous) and _reach_sufficient(current))))


def rate_delta(previous, current):
    return round(current - previous, 2) if previous is not None and current is not None else None


def archive_proof_is_well_formed(item, proof):
    """Pre-v5 snapshots lack BOTH bound membership and authenticated content.

    Releasing them would enable forgery or historical differencing.
    """
    return (item['metric_contract_version'] == P.ARCHIVE_CONTRACT_VERSION and
            isinstance(proof, dict) and proof.get('version') == P.ARCHIVE_CONTRACT_VERSION and
            isinstance(proof.get('nonce'), str) and len(proof['nonce']) == P.ARCHIVE_NONCE_HEX_LENGTH and
            isinstance(proof.get('membership_hmac'), str) and
            len(proof['membership_hmac']) == P.ARCHIVE_DIGEST_HEX_LENGTH and
            isinstance(proof.get('payload_hmac'), str) and
            len(proof['payload_hmac']) == P.ARCHIVE_DIGEST_HEX_LENGTH and
            item.get('stored_integrity_ok') is True)


def archive_release_status(item, permitted, verified, earliest_id):
    if not permitted:
        return 'current_scope_suppressed'
    if item['metric_contract_version'] < P.ARCHIVE_CONTRACT_VERSION:
        return 'legacy_unverified_snapshot'
    if not verified:
        return 'capture_population_or_integrity_changed'
    if item['id'] != earliest_id:
        # Once any snapshot of this exact scope was exposed, NEVER
        # expose a later one, even through a period filter or limit=1.
        return 'historical_temporal_suppressed'
    return GOVERNED_ARCHIVE
