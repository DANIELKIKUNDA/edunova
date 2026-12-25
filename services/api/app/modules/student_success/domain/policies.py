"""Who follows students up, what raises a signal, and how a plan is judged to work."""

STAFF_ROLES = frozenset({'owner', 'rector', 'admin', 'academic_admin', 'teacher'})
ACTION_SUPERVISOR_ROLES = frozenset({'owner', 'rector', 'admin', 'academic_admin'})

PRESENT_STATUSES = ('present', 'late')
SEVERAL_FAILED_RESULTS = 2
MIN_ATTENDANCE_RECORDS = 3
ATTENDANCE_WARNING_RATE = 75
ATTENDANCE_CRITICAL_RATE = 60
ATTENDANCE_CHANGE_POINTS = 5


def is_success_staff(role):
    return role in STAFF_ROLES


def can_supervise_actions(role):
    """May complete an action assigned to somebody else."""
    return role in ACTION_SUPERVISOR_ROLES


def attendance_summary(attendance):
    """(records, present or late, rate in percent); the rate is None without records."""
    total = len(attendance)
    present = sum(r.status in PRESENT_STATUSES for r in attendance)
    rate = round(present / total * 100, 2) if total else None
    return total, present, rate


def detect_signals(failed, attendance, total, rate):
    """(category, severity, kind, description, evidence) for each deterministic rule that fires."""
    rules = []
    if len(failed) >= SEVERAL_FAILED_RESULTS:
        rules.append(('academic', 'high', 'published_failures', f'{len(failed)} published course results are failed.', [r.evidence_hash for r in failed]))
    elif len(failed) == 1:
        rules.append(('academic', 'medium', 'published_failures', '1 published course result is failed.', [failed[0].evidence_hash]))
    if total >= MIN_ATTENDANCE_RECORDS and rate < ATTENDANCE_WARNING_RATE:
        rules.append(('attendance', 'high' if rate < ATTENDANCE_CRITICAL_RATE else 'medium', 'attendance_rate', f'Attendance rate is {rate}% across {total} closed-session records.', [f'{r.attendance_session_id}:{r.status}' for r in attendance]))
    return rules


def reassessment_outcome(previous, results, failed, total, rate):
    """Compare the current evidence with the latest earlier assessment of the plan."""
    too_little = not results and total < MIN_ATTENDANCE_RECORDS
    if not previous:
        return 'insufficient' if too_little else 'baseline'
    if too_little:
        return 'insufficient'
    prev = previous[-1]
    comparable_results = bool(results) and prev.published_results > 0
    comparable_attendance = total >= MIN_ATTENDANCE_RECORDS and prev.attendance_records >= MIN_ATTENDANCE_RECORDS
    if not (comparable_results or comparable_attendance):
        return 'insufficient'
    better = (comparable_results and failed < prev.failed_results) or (comparable_attendance and rate >= prev.attendance_rate + ATTENDANCE_CHANGE_POINTS)
    worse = (comparable_results and failed > prev.failed_results) or (comparable_attendance and rate <= prev.attendance_rate - ATTENDANCE_CHANGE_POINTS)
    return 'improved' if better and not worse else 'worsened' if worse and not better else 'stable'
