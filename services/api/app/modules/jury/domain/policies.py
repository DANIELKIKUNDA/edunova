"""Jury rules spanning several objects (student records are passed in as read)."""
from dataclasses import asdict
from hashlib import sha256
import json

from app.shared.domain.labels import label_key
from app.modules.jury.domain.lmd import honour_on
from app.modules.jury.domain.model import YearVerdict, JuryState, JuryDecision, has_all_marks, is_settled, JuryMemberRole, JuryVoteChoice


def ensure_curriculum_governs_cohort(binding, curriculum, curriculum_id, academic_year_id, cohort):
    if (not binding or binding.curriculum_id != curriculum_id or not curriculum
            or curriculum.effective_academic_year_id != academic_year_id
            or curriculum.program_unit_id != cohort.program_unit_id
            or curriculum.state.value != 'published'):
        raise ValueError('jury_curriculum_scope_mismatch')


def is_in_scope(student, session, institution_id):
    return bool(student and student.institution_id == institution_id and student.cohort_id == session.cohort_id
                and student.curriculum_id == session.curriculum_id and student.state == 'active')


def ensure_student_in_scope(student, session, institution_id):
    if not is_in_scope(student, session, institution_id):
        raise ValueError('jury_student_scope_mismatch')


def prior_sessions(session, others):
    """Closed sessions that judged the same class, year and semesters."""
    semesters = lambda s: s.rules.semesters if s.rules else None
    return [s for s in others if s.id != session.id and not s.is_open and s.cohort_id == session.cohort_id
            and s.academic_year_id == session.academic_year_id and s.curriculum_id == session.curriculum_id
            and semesters(s) == semesters(session)]


def students_who_passed(outcomes):
    return frozenset(o.student_id for o in outcomes if is_settled(o.decision))


def ensure_not_passed_already(student_id, passed):
    if student_id in passed:
        raise ValueError('jury_already_passed')


def complete_files(outcomes):
    return [o for o in outcomes if has_all_marks(o.decision)]


def incomplete_files(outcomes):
    return [o for o in outcomes if not has_all_marks(o.decision)]


def files_waiting(outcomes, expected_ids):
    """Files without all their marks, and students nobody has looked at."""
    outcomes = list(outcomes)
    return len(incomplete_files(outcomes)) + len(set(expected_ids) - {o.student_id for o in outcomes})


def reason_to_postpone(outcomes, expected_ids, reason):
    """A jury never closes on missing marks by accident: it postpones those files and says why."""
    if not complete_files(outcomes):
        raise ValueError('jury_no_complete_file')
    reason = (reason or '').strip()
    if not files_waiting(outcomes, expected_ids):
        return None
    if not reason:
        raise ValueError('jury_files_awaiting_marks')
    return reason


def session_registrations(session, registrations):
    """The registrations of the year, cohort and curriculum that the session judges."""
    return [r for r in registrations
            if r.academic_year_id == session.academic_year_id and r.cohort_id == session.cohort_id
            and r.curriculum_id == session.curriculum_id and r.state in {'enrolled', 'completed'}]


def ensure_academic_registration(registrations):
    if not registrations:
        raise ValueError('jury_academic_registration_required')


def registered_courses(registrations, course_registrations):
    ids = {r.id for r in registrations}
    return [c for c in course_registrations if c.registration_id in ids]


def ensure_course_results(courses):
    if not courses:
        raise ValueError('jury_course_results_missing')


def titles_without_mark(courses):
    return [c.course_title for c in courses if c.state == 'enrolled']


def deliberate(courses, min_credits):
    """Return (decision, earned credits).

    Credits are awarded only from canonical validated ECUE, never from
    unpublished gradebook drafts."""
    earned = round(sum(c.credits or 0 for c in courses if c.state in {'validated', 'exempted'}), 4)
    if any(c.state == 'enrolled' for c in courses):
        return JuryDecision.DEFERRED, earned
    return (JuryDecision.PASS if earned >= min_credits else JuryDecision.RETAKE), earned


def evidence_hash(session, courses, transcript=None):
    evidence = [{'id': c.id, 'course': c.curriculum_course_id, 'credits': c.credits, 'state': c.state.value}
                for c in sorted(courses, key=lambda c: c.id)]
    content = {'curriculum': session.curriculum_id, 'courses': evidence, 'rule': session.min_credits}
    if transcript is not None:
        rules = asdict(session.rules)
        if not rules['debt_credits']:
            del rules['debt_credits']  # sessions held before debts existed keep their fingerprint
        content |= {'rules': rules, 'transcript': asdict(transcript)}
    return sha256(json.dumps(content, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def ensure_quorum(session, members, outcomes, votes_for):
    """Enough voting members with a president, and every complete file carried by a majority."""
    if not _quorum_reached(session, members, outcomes, votes_for):
        raise ValueError('jury_quorum_not_reached')


def _quorum_reached(session, members, outcomes, votes_for):
    voting = [m for m in members if m.voting]
    if len(voting) < session.quorum or not any(m.role == JuryMemberRole.PRESIDENT for m in voting):
        return False
    eligible_ids = {m.account_id for m in voting}
    for outcome in complete_files(outcomes()):
        if not is_carried([v for v in votes_for(outcome.student_id) if v.account_id in eligible_ids], session.quorum):
            return False
    return True


def is_carried(votes, quorum):
    """Enough members spoke, and more of them for than against."""
    voters = {v.account_id for v in votes if v.choice != JuryVoteChoice.ABSTAIN}
    approvals = sum(1 for v in votes if v.choice == JuryVoteChoice.APPROVE)
    rejections = sum(1 for v in votes if v.choice == JuryVoteChoice.REJECT)
    return len(voters) >= quorum and approvals > rejections


def next_step(state, quorum, voting_members, has_president, files, files_to_vote, has_minutes, files_waiting=0):
    """What a session waits for, in the order a deliberation follows. None once published."""
    if state == JuryState.PUBLISHED:
        return None
    if state == JuryState.LOCKED:
        return 'publish' if has_minutes else 'minutes'
    if voting_members < quorum or not has_president:
        return 'members'
    if not files:
        return 'evaluate'
    if files == files_waiting:
        return 'marks'
    return 'vote' if files_to_vote else 'lock'


def ensure_evidence_current(outcomes, current_hash):
    """Recorded outcomes are void once the academic evidence behind them changed."""
    for outcome in outcomes:
        if current_hash(outcome.student_id) != outcome.evidence_hash:
            raise ValueError('jury_outcome_stale_academic_evidence')


def ensure_jury_right(allowed):
    if not allowed:
        raise PermissionError("jury_authorized_academic_officer_required")


def ensure_eligible_jury_member(may_sit):
    if not may_sit:
        raise ValueError('jury_member_not_eligible')


def is_jury_student(role):
    return role == 'student'

def is_published_session(session):
    return session.state.value == 'published'


def known_at(results, sitting):
    """By course registration, the last attempt that existed at that sitting; all of them when it is None."""
    known = {}
    for result in sorted(results, key=lambda r: r.attempt):
        if sitting is None or result.attempt <= sitting:
            known[result.course_registration_id] = result
    return known


def latest_decisions(decisions):
    """(session, outcome) pairs: the last word for each promotion, year and set of semesters."""
    last = {}
    for session, outcome in sorted(decisions, key=lambda d: (d[0].sitting, d[0].updated_at)):
        if has_all_marks(outcome.decision):
            last[session.cohort_id, session.academic_year_id, session.rules.semesters if session.rules else None] = (session, outcome)
    return tuple(last.values())


def ensure_ready_for_resits(session):
    """Students only sit again once the first decision is official, and marks were judged."""
    if session.state != JuryState.PUBLISHED:
        raise ValueError('jury_session_not_published')
    session.ensure_rules()


def was_marked(course):
    """Its state follows a mark: an exemption or a withdrawal does not change with a resit."""
    return course.state in {'validated', 'failed'}


def semesters_of_level(courses, level):
    """The semesters a year must have judged; a programme of several years marks the level of its courses."""
    own = {c.semester for c in courses if c.level and label_key(c.level) == label_key(level or '')}
    return frozenset(own or {c.semester for c in courses})


def decisions_by_semester(decisions, semesters):
    """(session, outcome) for each semester: the most recent official decision that judged it."""
    last = {}
    for session, outcome in sorted(decisions, key=lambda d: (d[0].updated_at, d[0].sitting)):
        if has_all_marks(outcome.decision):
            last.update({s: (session, outcome) for s in semesters if not session.semesters or s in session.semesters})
    return last


def year_verdict(by_semester, semesters):
    """One semester to take again is a year to take again; debts only matter when nothing else stops."""
    if not semesters or set(semesters) - by_semester.keys():
        return YearVerdict.WAITING
    decisions = {outcome.decision for _, outcome in by_semester.values()}
    if JuryDecision.RETAKE in decisions:
        return YearVerdict.REPEAT
    return YearVerdict.CARRY if JuryDecision.CARRY in decisions else YearVerdict.PASS


def ends_programme(courses, level):
    """The level that holds the last semester of the programme."""
    return bool(courses) and max(c.semester for c in courses) in semesters_of_level(courses, level)


def begins_programme(courses, level):
    return bool(courses) and min(c.semester for c in courses) in semesters_of_level(courses, level)


def year_result(by_semester):
    """(average, credits behind it, honour, scale): the official one, or the mean of one jury per semester."""
    judged = list({session.id: (session, outcome) for session, outcome in by_semester.values()}.values())
    scale = next((s.rules.honours for s, _ in reversed(judged) if s.rules), None)
    marked = [o for _, o in judged if o.average is not None]
    weight = sum(o.credits_required for o in marked)
    if not weight:
        return None, 0, None, scale
    if len(judged) == 1:
        return marked[0].average, weight, marked[0].honour, scale
    average = round(sum(o.average * o.credits_required for o in marked) / weight, 2)
    return average, weight, honour_on(scale, average), scale


def not_earned(course):
    """Outside a jury that compensates, only a validated or exempted course is earned."""
    return course.state not in {'validated', 'exempted'}
