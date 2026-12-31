"""Read side of the blocking rules: never writes."""
from app.modules.access_control.application.contracts import Permission
from app.modules.access_control.application.ports import AccessRights
from app.modules.student_holds.domain.model import (
    LABELS, HoldRules, ensure_may_change, ensure_not_stopped, has_overdue)


class StudentHoldQueries:
    def __init__(self, repo, balances, rights: AccessRights, now):
        self.repo = repo
        self.balances = balances
        self.rights = rights
        self.now = now

    def rules(self, institution):
        return self.repo.rules(institution) or HoldRules(institution)

    def stopped(self, institution, student_id):
        rules = self.rules(institution)
        if not rules.blocked:
            return frozenset()
        overdue = has_overdue(self.balances.balances(institution, student_id, self.now().date()))
        return rules.stopped(has_overdue_payment=overdue)

    def ensure_clear(self, institution, student_id, process):
        ensure_not_stopped(process, self.stopped(institution, student_id))

    def ensure_manager(self, actor, institution):
        ensure_may_change(self.rights.rights_of(institution, actor).allows(Permission.SETTINGS_HOLDS))

    def settings(self, actor, institution):
        self.ensure_manager(actor, institution)
        return rules_view(self.rules(institution))


def rules_view(rules):
    return {'row_version': rules.row_version,
            'processes': [{'code': code, 'label': label, 'blocked': code in rules.blocked}
                          for code, label in LABELS.items()]}
