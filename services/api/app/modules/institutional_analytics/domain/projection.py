"""What institutional records add up to, and when releasing a figure would expose individuals.

The repository reads the records; every figure and disclosure decision is made here.
"""
from collections import defaultdict
from math import isfinite

from app.modules.institutional_analytics.domain.governance import InstitutionalAnalyticsPolicy as P

ATTENDANCE_STATUSES = ('present', 'late', 'absent', 'justified')
MARK_ATTENDANCES = ('present', 'absent', 'justified_absence', 'exempt')


def pct(n, d):
    return round(n / d * 100, 2) if d else None


def descendant_program_ids(units, unit_id):
    """Every programme at or below an academic unit, without repeats; cycles are ignored."""
    children = defaultdict(list)
    for r in units:
        children[r.parent_id].append(r)
    out = []; stack = [unit_id]; seen = set()
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        for r in children.get(cur, []):
            if r.kind == 'program':
                out.append(r.id)
            stack.append(r.id)
    root = next((r for r in units if r.id == unit_id), None)
    if root and root.kind == 'program':
        out.append(root.id)
    return tuple(dict.fromkeys(out))


def peer_view_unverifiable(row, period_id):
    """An audience that cannot be located in the period fails closed."""
    return not row or bool(period_id and row.academic_period_id != period_id)


def peer_overlap_discloses(parent_population, target_size, peer_counts):
    """True if a releasable peer cohort differs from the target audience by 1-2 people.

    `peer_counts` holds (peer size, students shared with the target) pairs.
    """
    if type(parent_population) is not int or target_size > parent_population:
        return True  # incoherent membership: no statistical release
    for peer_size, intersection in peer_counts:
        if peer_size > parent_population or intersection > min(target_size, peer_size):
            return True  # contradictory populations must fail closed
        if peer_size < P.MIN_DISCLOSURE_STUDENTS or intersection == 0:
            continue
        peer_complement = parent_population - peer_size
        # A peer whose own release would be blocked by the parent
        # complement rule cannot be used to derive this difference.
        if peer_complement not in (0,) and peer_complement < P.MIN_SAFE_COMPLEMENT_STUDENTS:
            continue
        only_target = target_size - intersection
        only_peer = peer_size - intersection
        if (0 < only_target < P.MIN_SAFE_COMPLEMENT_STUDENTS) or (0 < only_peer < P.MIN_SAFE_COMPLEMENT_STUDENTS):
            return True
    return False


def eligible_students(cohort_ids, enrollments):
    eligible = {c: set() for c in cohort_ids}
    for e in enrollments:
        eligible[e.cohort_id].add(e.student_account_id)
    return eligible


def governed_attendance(records, closed_sessions, offering_cohort, eligible):
    """Only clear records of learners actively enrolled in the session's cohort."""
    session_offering = {x.id: x.offering_id for x in closed_sessions}
    return [r for r in records
            if r.student_account_id in eligible.get(offering_cohort.get(session_offering.get(r.attendance_session_id)), set())
            and r.review == 'clear']


def attendance_trusted(records):
    return all(r.status in ATTENDANCE_STATUSES for r in records)


def governed_submissions(submissions, assignments, offering_cohort, eligible):
    assignment_offering = {a.id: a.offering_id for a in assignments}
    return [sub for sub in submissions if sub.student_account_id in
            eligible.get(offering_cohort.get(assignment_offering.get(sub.assignment_id)), set())]


def submission_opportunities(assignments, offering_cohort, enrollment_by_cohort):
    return sum(enrollment_by_cohort.get(offering_cohort.get(a.offering_id), 0) for a in assignments)


def grading_contract_valid(gradebook, components, institution_id):
    return (isfinite(float(gradebook.pass_percent)) and 0 <= gradebook.pass_percent <= 100
            and all(isfinite(float(c.max_score)) and float(c.max_score) > 0 and
                    isfinite(float(c.weight_percent)) and float(c.weight_percent) > 0 and
                    c.institution_id == institution_id and c.gradebook_id == gradebook.id for c in components)
            and abs(sum(float(c.weight_percent) for c in components) - 100) < 0.01)


def legacy_marks_by_student(marks):
    """Lot-27 contract: the last mark read for a component wins."""
    by = defaultdict(dict)
    for mark in marks:
        by[mark.student_account_id][mark.component_id] = mark
    return by


def governed_marks_by_student(marks, components, institution_id, gradebook_id):
    """None when any mark contradicts the grading contract.

    Foreign components, duplicated mark rows and invalid scores must never be
    reinterpreted as a legitimate grade.
    """
    by = defaultdict(dict)
    contradictory = False
    component_by_id = {c.id: c for c in components}
    for mark in marks:
        comp = component_by_id.get(mark.component_id)
        if not comp or mark.institution_id != institution_id or mark.gradebook_id != gradebook_id:
            contradictory = True; continue
        if mark.component_id in by[mark.student_account_id]:
            contradictory = True; continue
        if (mark.attendance not in MARK_ATTENDANCES or
                (mark.attendance == 'present' and
                 (mark.score is None or not isfinite(float(mark.score)) or
                  not 0 <= float(mark.score) <= float(comp.max_score))) or
                (mark.attendance == 'absent' and mark.score is not None and
                 (not isfinite(float(mark.score)) or float(mark.score) != 0))):
            contradictory = True; continue
        by[mark.student_account_id][mark.component_id] = mark
    return None if contradictory else by


def complete_results(marks_by_student, components, pass_percent):
    """(student, weighted percentage, passed) for learners holding every component."""
    results = []
    for stu, mm in marks_by_student.items():
        if not all(c.id in mm for c in components):
            continue
        # An unjustified absence counts as zero, with or without a recorded score.
        if any(mm[c.id].attendance in ('justified_absence', 'exempt')
               or (mm[c.id].attendance != 'absent' and mm[c.id].score is None) for c in components):
            continue
        total = 0.0
        for c in components:
            mark = mm[c.id]
            score = 0.0 if mark.attendance == 'absent' else float(mark.score)
            total += (score / float(c.max_score) * 100) * (float(c.weight_percent) / 100)
        results.append((stu, total, total >= float(pass_percent)))
    return results


def metric_contributors(attendance_records, submitters, result_accounts):
    """Internal-only disclosure metadata: repeated sessions or multiple
    gradebooks for one student do not create three distinct people."""
    return {'attendance.attendance_rate': len({r.student_account_id for r in attendance_records}),
            'assignments.submission_rate': len({student for _, student in submitters}),
            'results.pass_rate': len(result_accounts)}


def attendance_figures(records):
    ast = defaultdict(int)
    for r in records:
        ast[r.status] += 1
    total = sum(ast.values()); present = ast['present'] + ast['late']
    return {'records': total, 'present': ast['present'], 'late': ast['late'], 'absent': ast['absent'],
            'justified': ast['justified'], 'attendance_rate': pct(present, total),
            'absence_rate': pct(ast['absent'], total)}


def teaching_figures(sessions, topics):
    valid = [x for x in sessions if x.state != 'cancelled']; completed = sum(x.state == 'completed' for x in valid)
    taught = sum(t.state == 'taught' for t in topics); topic_total = sum(t.state != 'skipped' for t in topics)
    return {'sessions_total': len(valid), 'sessions_completed': completed,
            'completion_rate': pct(completed, len(valid)), 'topics_total': topic_total, 'topics_taught': taught,
            'syllabus_coverage_rate': pct(taught, topic_total)}


def assessment_figures(results):
    bloom_sum = defaultdict(float); bloom_n = defaultdict(int)
    for r in results:
        for k, v in (r.by_bloom or {}).items():
            if isinstance(v, (int, float)):
                bloom_sum[k] += float(v); bloom_n[k] += 1
    by_bloom = {k: round(bloom_sum[k] / bloom_n[k], 2) for k in sorted(bloom_sum)}
    avg = round(sum(r.percent for r in results) / len(results), 2) if results else None
    passed = sum(bool(r.passed) for r in results)
    return {'attempts': len(results), 'average_percent': avg, 'pass_rate': pct(passed, len(results)),
            'by_bloom': by_bloom}


def knowledge_figures(concepts, relations):
    return {'published_concepts': len(concepts), 'published_relations': len(relations),
            'courses_covered': len({x.course_id for x in concepts if x.course_id})}


def empty_snapshot(i, p, c, o):
    return {'institution_id': i, 'scope': {'academic_period_id': p, 'academic_unit_id': None, 'cohort_id': c, 'offering_id': o}, 'population': {'active_enrollments': 0, 'offerings': 0}, 'teaching': {'sessions_total': 0, 'sessions_completed': 0, 'completion_rate': None, 'topics_total': 0, 'topics_taught': 0, 'syllabus_coverage_rate': None}, 'attendance': {'records': 0, 'present': 0, 'late': 0, 'absent': 0, 'justified': 0, 'attendance_rate': None, 'absence_rate': None}, 'assignments': {'assignments': 0, 'submission_opportunities': 0, 'submitted': 0, 'submission_rate': None}, 'results': {'complete_results': 0, 'passed': 0, 'pass_rate': None}, '_student_results': []}


def empty_intelligence():
    return {'assessment': {'attempts': 0, 'average_percent': None, 'pass_rate': None, 'by_bloom': {}},
            'knowledge_graph': {'published_concepts': 0, 'published_relations': 0, 'courses_covered': 0}}
