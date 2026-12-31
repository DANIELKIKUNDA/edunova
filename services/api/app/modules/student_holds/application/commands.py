"""Write side of the blocking rules."""
from app.modules.student_holds.application.queries import StudentHoldQueries, rules_view
from app.shared.application.ports.unit_of_work import transactional


class StudentHoldCommands:
    def __init__(self, queries: StudentHoldQueries, unit_of_work, repo, now, audit):
        self.queries = queries
        self.unit_of_work = unit_of_work
        self.repo = repo
        self.now = now
        self.audit = audit

    @transactional
    def change_rules(self, actor, institution, blocked, expected_version):
        self.queries.ensure_manager(actor, institution)
        before = self.queries.rules(institution)
        after = before.change(blocked, expected_version, actor, self.now())
        self.repo.save(after)
        self.audit.write(actor_id=actor, action='student_holds.rules_changed', entity_type='student_hold_rules',
                         entity_id=institution, metadata={'before': sorted(before.blocked), 'after': sorted(after.blocked)})
        return rules_view(after)
