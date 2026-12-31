"""Jury rules spanning several objects (student records are passed in as read)."""
from dataclasses import asdict
from hashlib import sha256
import json

from app.modules.jury.domain.model import JuryDecision, JuryMemberRole, JuryVoteChoice


def ensure_curriculum_governs_cohort(binding, curriculum, curriculum_id, academic_year_id, cohort):
    if (not binding or binding.curriculum_id != curriculum_id or not curriculum
            or curriculum.effective_academic_year_id != academic_year_id
            or curriculum.program_unit_id != cohort.program_unit_id
            or curriculum.state.value != 'published'):
        raise ValueError('jury_curriculum_scope_mismatch')


def ensure_student_in_scope(student, session, institution_id):
    if (not student or student.institution_id != institution_id
            or student.cohort_id != session.cohort_id
            or student.curriculum_id != session.curriculum_id
            or student.state != 'active'):
        raise ValueError('jury_student_scope_mismatch')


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
        content |= {'rules': asdict(session.rules), 'transcript': asdict(transcript)}
    return sha256(json.dumps(content, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def ensure_quorum(session, members, outcomes, votes_for):
    """Enough voting members with a president, and every outcome carried by a majority."""
    if not _quorum_reached(session, members, outcomes, votes_for):
        raise ValueError('jury_quorum_not_reached')


def _quorum_reached(session, members, outcomes, votes_for):
    voting = [m for m in members if m.voting]
    if len(voting) < session.quorum or not any(m.role == JuryMemberRole.PRESIDENT for m in voting):
        return False
    eligible_ids = {m.account_id for m in voting}
    for outcome in outcomes():
        votes = [v for v in votes_for(outcome.student_id) if v.account_id in eligible_ids]
        voters = {v.account_id for v in votes if v.choice != JuryVoteChoice.ABSTAIN}
        approvals = sum(1 for v in votes if v.choice == JuryVoteChoice.APPROVE)
        rejections = sum(1 for v in votes if v.choice == JuryVoteChoice.REJECT)
        if len(voters) < session.quorum or approvals <= rejections:
            return False
    return True


def ensure_evidence_current(outcomes, current_hash):
    """Recorded outcomes are void once the academic evidence behind them changed."""
    for outcome in outcomes:
        if current_hash(outcome.student_id) != outcome.evidence_hash:
            raise ValueError('jury_outcome_stale_academic_evidence')


# Campus roles (their string values) allowed to run a jury.
JURY_OFFICER_ROLES = frozenset({'owner', 'rector', 'academic_admin'})


def is_jury_officer(role) -> bool:
    return role in JURY_OFFICER_ROLES

def eligible_jury_member(member) -> bool:
    return bool(member and is_jury_officer(member.role))

def ensure_eligible_jury_member(member):
    if not eligible_jury_member(member):
        raise ValueError('jury_member_not_eligible')

def is_jury_student(role):
    return role == 'student'

def is_published_session(session):
    return session.state.value == 'published'
