from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import Any

class JuryState(StrEnum):
    DRAFT = 'draft'
    LOCKED = 'locked'
    PUBLISHED = 'published'

JURY_DOCUMENTS = frozenset({'grille', 'palmares'})

class JuryDecision(StrEnum):
    PASS = 'pass'
    CARRY = 'carry'  # moves on, and still owes a few credits
    RETAKE = 'retake'
    DEFERRED = 'deferred'


class YearVerdict(StrEnum):
    """What official decisions say of a whole year, whatever the number of juries."""
    PASS = 'pass'
    CARRY = 'carry'
    REPEAT = 'repeat'
    WAITING = 'waiting'  # some semester has no official decision yet


def is_settled(decision):
    """Passed, or allowed to move on: a later session does not judge the file again."""
    return decision in {JuryDecision.PASS, JuryDecision.CARRY}


def must_take_again(decision):
    return decision in {JuryDecision.RETAKE, JuryDecision.CARRY}


def has_all_marks(decision):
    """A file without all its marks is postponed: there is nothing to judge yet."""
    return decision != JuryDecision.DEFERRED

@dataclass(frozen=True)
class JurySession:
    id: str
    institution_id: str
    cohort_id: str
    curriculum_id: str
    academic_year_id: str
    name: str
    min_credits: float
    state: JuryState
    row_version: int
    created_by: str
    created_at: datetime
    updated_at: datetime
    quorum: int = 1
    rules: Any = None  # LmdRules; None for sessions judged on credits alone
    deferral_reason: str | None = None  # why files were postponed to a later session
    sitting: int = 1  # the marks it knows: those of the first assessment, then of each resit

    @staticmethod
    def ensure_rule_is_valid(name, min_credits, quorum):
        if not name.strip() or not 0 <= min_credits <= 600 or not 1 <= quorum <= 100:
            raise ValueError('jury_invalid_rule')

    def ensure_version(self, expected_version):
        if self.row_version != expected_version:
            raise ValueError('jury_concurrent_modification')

    def ensure_open(self):
        """Outcomes, members and votes only change while the session is a draft."""
        if self.state != JuryState.DRAFT:
            raise ValueError('jury_session_locked')

    def ensure_minutes_allowed(self):
        if self.state not in {JuryState.LOCKED, JuryState.PUBLISHED}:
            raise ValueError('jury_minutes_require_locked_session')

    def ensure_lockable(self, outcomes):
        if self.state != JuryState.DRAFT or not outcomes:
            raise ValueError('jury_cannot_lock_empty_or_finalized')

    def ensure_publishable(self, minutes):
        if self.state != JuryState.LOCKED:
            raise ValueError('jury_session_must_be_locked')
        if not minutes():
            raise ValueError('jury_minutes_required_before_publication')

    @property
    def is_open(self):
        return self.state == JuryState.DRAFT

    def ensure_rules(self):
        if not self.rules:
            raise ValueError('jury_session_without_lmd_rules')

    def ensure_document_allowed(self, kind):
        """The honours list is official: it exists only once the session is locked."""
        if kind not in JURY_DOCUMENTS:
            raise ValueError('jury_unknown_document')
        if kind == 'palmares' and self.is_open:
            raise ValueError('jury_session_not_locked')

    @property
    def semesters(self):
        return self.rules.semesters if self.rules else ()

    def _moved_to(self, state, now, **more):
        return replace(self, state=state, row_version=self.row_version + 1, updated_at=now, **more)

    def locked(self, now, deferral_reason=None):
        return self._moved_to(JuryState.LOCKED, now, deferral_reason=deferral_reason)

    def published(self, now):
        return self._moved_to(JuryState.PUBLISHED, now)

@dataclass(frozen=True)
class JuryOutcome:
    id: str
    session_id: str
    student_id: str
    decision: JuryDecision
    credits_earned: float
    credits_required: float
    evidence_hash: str
    decided_by: str
    reason: str
    created_at: datetime
    average: float | None = None
    honour: str | None = None

    @staticmethod
    def ensure_reason(reason):
        if not reason.strip():
            raise ValueError('jury_decision_reason_required')

class JuryMemberRole(StrEnum):
    PRESIDENT = "president"
    SECRETARY = "secretary"
    MEMBER = "member"

class JuryVoteChoice(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    ABSTAIN = "abstain"

@dataclass(frozen=True)
class JuryMember:
    id: str
    session_id: str
    account_id: str
    role: JuryMemberRole
    voting: bool
    created_at: datetime

    @staticmethod
    def appoint(id, session_id, account_id, *, role, voting, member, existing, now):
        """An active member sits once, and a jury has a single president.

        `existing` returns the members already sitting."""
        if not member:
            raise ValueError('jury_member_not_active')
        if account_id in {m.account_id for m in existing()}:
            raise ValueError('jury_member_duplicate')
        if role == 'president' and any(m.role == JuryMemberRole.PRESIDENT for m in existing()):
            raise ValueError('jury_president_already_exists')
        return JuryMember(id, session_id, account_id, JuryMemberRole(role), bool(voting), now)

@dataclass(frozen=True)
class JuryVote:
    id: str
    session_id: str
    student_id: str
    account_id: str
    choice: JuryVoteChoice
    rationale: str
    created_at: datetime

    @staticmethod
    def cast(id, session_id, student_id, account_id, *, outcome, votes, choice, rationale, now):
        """One motivated vote per member, on an outcome already recorded.

        `votes` returns the votes already cast for this student."""
        if not outcome:
            raise ValueError('jury_outcome_required_before_vote')
        if not has_all_marks(outcome.decision):
            raise ValueError('jury_marks_missing')
        if any(v.account_id == account_id for v in votes()):
            raise ValueError('jury_vote_already_cast')
        if not rationale.strip():
            raise ValueError('jury_vote_rationale_required')
        return JuryVote(id, session_id, student_id, account_id, JuryVoteChoice(choice), rationale.strip(), now)

@dataclass(frozen=True)
class JuryMinutes:
    id: str
    session_id: str
    content_hash: str
    outcome_count: int
    generated_by: str
    generated_at: datetime
