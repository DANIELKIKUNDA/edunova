"""Write side of the holds: every change is one audited transaction."""
from uuid import uuid4

from app.modules.access_control.application.contracts import Permission as P
from app.modules.student_holds.application.queries import StudentHoldQueries, placed_view, policy_view, waiver_view
from app.modules.student_holds.domain.model import PlacedHold, Waiver, ensure_found
from app.shared.application.ports.unit_of_work import transactional


class StudentHoldCommands:
    def __init__(self, queries: StudentHoldQueries, unit_of_work, repo, now, audit):
        self.queries = queries
        self.unit_of_work = unit_of_work
        self.repo = repo
        self.now = now
        self.audit = audit

    def _audit(self, actor, action, target, **details):
        self.audit.write(actor_id=actor, action='student_holds.' + action, entity_type='student_hold',
                         entity_id=target, metadata=details)

    @transactional
    def change_policy(self, actor, institution, blocked, expected_version):
        self.queries.ensure_manager(actor, institution)
        before = self.queries.policy(institution)
        after = before.change(blocked, expected_version, actor, self.now())
        self.repo.save_policy(after)
        flat = lambda policy: sorted(f'{reason}:{process}' for reason, process in policy.blocked)
        self._audit(actor, 'policy_changed', institution, before=flat(before), after=flat(after))
        return policy_view(after)

    @transactional
    def place(self, actor, institution, student_id, reason, processes, expires_on=None):
        self.queries.student_for(actor, institution, student_id, P.HOLDS_PLACE)
        hold = PlacedHold.place(uuid4().hex, institution, student_id, reason, processes, expires_on, actor, self.now())
        self.repo.add_placed(hold)
        self._audit(actor, 'placed', hold.id, student_id=student_id, processes=sorted(hold.processes))
        return placed_view(hold, self.now().date())

    @transactional
    def release(self, actor, institution, student_id, hold_id, note):
        self.queries.student_for(actor, institution, student_id, P.HOLDS_RELEASE)
        hold = ensure_found(next((h for h in self.repo.placed(institution, student_id) if h.id == hold_id), None))
        released = hold.release(note, actor, self.now())
        self.repo.save_release(released)
        self._audit(actor, 'released', hold_id, student_id=student_id, note=released.release_note)
        return placed_view(released, self.now().date())

    @transactional
    def waive(self, actor, institution, student_id, processes, reason, until):
        self.queries.student_for(actor, institution, student_id, P.HOLDS_OVERRIDE)
        waiver = Waiver.grant(uuid4().hex, institution, student_id, processes, reason, until, actor, self.now())
        self.repo.add_waiver(waiver)
        self._audit(actor, 'waived', waiver.id, student_id=student_id, processes=sorted(waiver.processes),
                    until=waiver.until.isoformat())
        return waiver_view(waiver, self.now().date())
