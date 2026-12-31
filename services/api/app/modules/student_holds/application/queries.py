"""Read side of the holds: never writes."""
from app.modules.access_control.application.contracts import Permission as P
from app.modules.access_control.application.ports import AccessRights
from app.modules.student_holds.application.ports import Balances, LateLoans, StudentFiles
from app.modules.student_holds.domain.model import (
    PROCESS_LABELS, REASON_LABELS, HoldPolicy, ensure_found, ensure_may, ensure_not_stopped, reasons_of, situations)


class StudentHoldQueries:
    def __init__(self, repo, files: StudentFiles, balances: Balances, loans: LateLoans, rights: AccessRights, now):
        self.repo = repo
        self.files = files
        self.balances = balances
        self.loans = loans
        self.rights = rights
        self.now = now

    def policy(self, institution):
        return self.repo.policy(institution) or HoldPolicy(institution)

    def situations(self, institution, student):
        """Everything weighing on a student (an object with `id` and `account_id`)."""
        now = self.now()
        reasons = reasons_of(self.balances.balances(institution, student.id, now.date()),
                             self.loans.late_loans(institution, student.account_id, now))
        return situations(self.policy(institution), reasons, self.repo.placed(institution, student.id),
                          self.repo.waivers(institution, student.id), now.date())

    def ensure_clear(self, institution, student_id, process):
        student = self.files.file(institution, student_id)
        if student:
            ensure_not_stopped(process, self.situations(institution, student))

    def ensure_account_clear(self, institution, account_id, process):
        """Staff and anyone without a student file are never concerned."""
        student = self.files.file_of_account(institution, account_id)
        if student:
            ensure_not_stopped(process, self.situations(institution, student))

    def student_for(self, actor, institution, student_id, permission):
        student = ensure_found(self.files.file(institution, student_id))
        ensure_may(self.rights.rights_of(institution, actor).allows_for(permission, student.program_unit_id))
        return student

    def of_student(self, actor, institution, student_id):
        student = self.student_for(actor, institution, student_id, P.HOLDS_VIEW)
        today = self.now().date()
        return {'situations': [situation_view(s) for s in self.situations(institution, student)],
                'placed': [placed_view(h, today) for h in self.repo.placed(institution, student_id)],
                'waivers': [waiver_view(w, today) for w in self.repo.waivers(institution, student_id)],
                'processes': [{'code': code, 'label': label} for code, label in PROCESS_LABELS.items()]}

    def ensure_manager(self, actor, institution):
        ensure_may(self.rights.rights_of(institution, actor).allows(P.SETTINGS_HOLDS))

    def settings(self, actor, institution):
        self.ensure_manager(actor, institution)
        return policy_view(self.policy(institution))


def policy_view(policy):
    return {'row_version': policy.row_version,
            'reasons': [{'code': reason, 'label': label, 'blocked': sorted(policy.stops(reason))}
                        for reason, label in REASON_LABELS.items()],
            'processes': [{'code': code, 'label': label} for code, label in PROCESS_LABELS.items()]}


def situation_view(s):
    return {'code': s.code, 'label': s.label, 'stops': sorted(s.stops), 'waived': sorted(s.waived)}


def placed_view(h, today):
    return {'id': h.id, 'reason': h.reason, 'processes': sorted(h.processes), 'placed_at': h.placed_at,
            'expires_on': h.expires_on, 'active': h.is_active(today), 'released_at': h.released_at,
            'release_note': h.release_note}


def waiver_view(w, today):
    return {'id': w.id, 'reason': w.reason, 'processes': sorted(w.processes), 'until': w.until,
            'active': w.is_active(today), 'granted_at': w.granted_at}
