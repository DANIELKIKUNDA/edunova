"""Write side of resits: every method is one transaction."""
from uuid import uuid4

from app.modules.access_control.application.contracts import Permission as P
from app.modules.resits.application.access import ResitAccess
from app.modules.resits.application.ports import Results, Retakes
from app.modules.resits.domain.model import ResitCourse, ResitEntry, ResitSession, as_percent
from app.modules.resits.domain.policies import found
from app.shared.application.ports.unit_of_work import transactional


class ResitCommands:
    def __init__(self, repo, access: ResitAccess, retakes: Retakes, results: Results, unit_of_work, now, audit=None):
        self.repo = repo
        self.access = access
        self.retakes = retakes
        self.results = results
        self.unit_of_work = unit_of_work
        self.now = now
        self.audit = audit

    def _audit(self, actor, action, target, metadata=None):
        if self.audit:
            self.audit.record(actor_id=actor, action=action, target_type='resit', target_id=target, metadata=metadata or {})

    @transactional
    def open(self, actor, institution, jury_session_id, name, kept_mark='best'):
        """One sheet per course, holding only the students who failed it."""
        self.access.require_cohort(actor, institution, self.retakes.scope(institution, jury_session_id), P.JURY_CREATE)
        now = self.now()
        retakes = self.retakes.of_session(institution, jury_session_id)
        session = ResitSession.open(uuid4().hex, institution, retakes, name=name, kept_mark=kept_mark,
                                    earlier=self.repo.of_jury(jury_session_id), created_by=actor, now=now)
        self.repo.add_session(session)
        sheets = {}
        for x in retakes.courses:
            key = x.curriculum_course_id, x.offering_id
            if key not in sheets:
                sheets[key] = ResitCourse(uuid4().hex, session.id, institution, *key, x.title, None, None, None, None, 1)
        self.repo.add_courses(sheets.values())
        self.repo.add_entries([ResitEntry(
            uuid4().hex, sheets[x.curriculum_course_id, x.offering_id].id, x.student_id, x.student_account_id,
            x.course_registration_id, x.mark, None, False, None, 1, now) for x in retakes.courses])
        self._audit(actor, 'resit.session.opened', session.id, {'jury_session_id': jury_session_id, 'sheets': len(sheets)})
        return session

    def _sheet(self, actor, institution, course_id, permission):
        """The locked sheet, once the right over it is checked."""
        course = found(self.repo.course_for_update(institution, course_id))
        session = self.repo.session(institution, course.session_id)
        self.access.require_course(actor, institution, session, course, permission)
        return session, course

    @transactional
    def plan(self, actor, institution, course_id, expected_version, starts_at, room=None):
        _, course = self._sheet(actor, institution, course_id, P.MARKS_EXAMS)
        planned = course.planned(expected_version, starts_at, room)
        self.repo.update_course(planned)
        self._audit(actor, 'resit.exam.planned', course.id)
        return planned

    @transactional
    def mark(self, actor, institution, course_id, entry_id, expected_version, obtained=None, absent=False):
        _, course = self._sheet(actor, institution, course_id, P.MARKS_ENTER)
        course.ensure_open()
        entry = found(next((e for e in self.repo.entries(course.id) if e.id == entry_id), None))
        marked = entry.marked(expected_version, obtained, absent, actor, self.now())
        self.repo.update_entry(marked)
        self._audit(actor, 'resit.mark.set', entry.id)
        return marked

    @transactional
    def publish(self, actor, institution, course_id, expected_version):
        """The sheet becomes official: each student gets a second attempt beside the first."""
        session, course = self._sheet(actor, institution, course_id, P.MARKS_PUBLISH)
        entries = self.repo.entries(course.id)
        published = course.published(expected_version, entries, actor, self.now())
        self.repo.update_course(published)
        for e in entries:
            self.results.record_resit_result(
                actor, institution, e.student_id, e.course_registration_id, attempt=session.sitting, source_id=session.id,
                obtained_percent=as_percent(e.obtained), percent=as_percent(session.retained(e)),
                passed=session.is_passed(e))
        self._audit(actor, 'resit.course.published', course.id, {'students': len(entries)})
        return published
