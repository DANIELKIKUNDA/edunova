"""The whole file of a student on one screen. Read side only: this context has no commands."""
from app.modules.access_control.application.contracts import Permission
from app.modules.access_control.application.ports import AccessRights
from app.modules.student_overview.application.ports import (
    Attendance, CampusAccess, Documents, Money, PublishedResults, Requests, StopRules, StudentFiles)
from app.modules.student_overview.domain.access import Section, ensure_may_search, ensure_readable, readable_sections
from app.modules.student_overview.domain.model import (
    EVENTS_SHOWN, REQUESTS_SHOWN, SEARCH_LIMIT, Balance, attendance_percent, attention_points, distinct_courses, of_present_cycle,
    marks_are_stopped, visible_situations,
    is_overdue, is_registered, progress, search_text)


class StudentOverviewQueries:
    def __init__(self, campus: CampusAccess, files: StudentFiles, results: PublishedResults, attendance: Attendance,
                 money: Money, requests: Requests, documents: Documents, now,
                 rights: AccessRights, stops: StopRules):
        self.campus = campus
        self.files = files
        self.results = results
        self.attendance = attendance
        self.money = money
        self.requests = requests
        self.documents = documents
        self.now = now
        self.rights = rights
        self.stops = stops

    def _rights(self, actor, institution):
        if not self.campus.active_member(institution, actor):
            raise PermissionError('campus_membership_required')
        return self.rights.rights_of(institution, actor)

    def search(self, actor, institution, text):
        units = self._rights(actor, institution).units_for(Permission.STUDENT_OPEN)
        ensure_may_search(units)
        found = self.files.search(institution, search_text(text), SEARCH_LIMIT + 1, units)
        return {'students': [self._card(institution, s) for s in found[:SEARCH_LIMIT]],
                'truncated': len(found) > SEARCH_LIMIT}

    def overview(self, actor, institution, student_id):
        rights = self._rights(actor, institution)
        student = self.files.file(institution, student_id)
        if not student:
            ensure_may_search(rights.units_for(Permission.STUDENT_OPEN))
            raise ValueError('student_record_not_found')
        return self._assemble(institution, student, ensure_readable(readable_sections(
            rights.permissions_for(student.program_unit_id), own_file=student.account_id == actor)), own_file=student.account_id == actor)

    def my_overview(self, actor, institution):
        self._rights(actor, institution)
        student = self.files.file_of_account(institution, actor)
        if not student:
            raise ValueError('student_record_not_found')
        return self._assemble(institution, student, readable_sections((), own_file=True), own_file=True)

    def my_attention(self, actor, institution):
        """Only what the student has to settle, without opening the whole file. None without a file."""
        self._rights(actor, institution)
        student = self.files.file_of_account(institution, actor)
        if not student:
            return None
        situations = self.stops.situations(institution, student)
        return {'student_id': student.id, 'marks_hidden': marks_are_stopped(situations),
                'points': self._attention(
                    institution, student, self.files.registrations(institution, student.id), situations,
                    self._balances(institution, student),
                    self.requests.of_student(institution, student.id, REQUESTS_SHOWN))}

    def _balances(self, institution, student):
        return [Balance(*row) for row in self.money.balances(institution, student.id, self.now().date())]

    def _attention(self, institution, student, registrations, situations, balances, requests):
        return [{**p.__dict__, 'blocking': bool(p.blocks)} for p in attention_points(
            student_state=student.state, balances=balances, requests=requests, situations=situations,
            registered_this_year=is_registered(registrations, lambda year: self.campus.is_open_period(
                institution, year, self.now().date())))]

    def _card(self, institution, student):
        cohort = self.campus.cohort_label(institution, student.cohort_id)
        return {'id': student.id, 'matricule': student.matricule, 'state': student.state,
                'name': f'{student.given_names} {student.family_name}'.strip(),
                'cohort': cohort.name if cohort else None}

    def _assemble(self, institution, student, sections, *, own_file):
        """Only the sections the reader may see are even fetched."""
        registrations = self.files.registrations(institution, student.id)
        situations = visible_situations(self.stops.situations(institution, student), sections)
        balances = requests = ()
        view = {'sections': sorted(s.value for s in sections), 'student': self._card(institution, student),
                'registrations': [self._registration(institution, r) for r in registrations]}
        if Section.CONTACTS in sections:
            view['contacts'] = {'phone': student.phone_number, 'email': student.email}
        if Section.ACADEMICS in sections:
            view['academics'] = self._academics(institution, student, registrations,
                                               hide_marks=own_file and marks_are_stopped(situations))
        if Section.ATTENDANCE in sections:
            view['attendance_percent'] = attendance_percent(
                self.attendance.statuses_of_student(institution, student.account_id))
        if sections & {Section.FINANCE, Section.FINANCE_STATUS}:
            balances = self._balances(institution, student)
            view['finance'] = self._finance(balances, with_amounts=Section.FINANCE in sections)
        if Section.REQUESTS in sections:
            requests = self.requests.of_student(institution, student.id, REQUESTS_SHOWN)
            view['requests'] = [r.__dict__ for r in requests]
        if Section.DOCUMENTS in sections:
            view['documents'] = [d.__dict__ for d in self.documents.of_student(institution, student.id)]
        if Section.HISTORY in sections:
            view['history'] = [e.__dict__ for e in self.files.recent_events(student.id, EVENTS_SHOWN)]
        view['attention'] = self._attention(institution, student, registrations, situations, balances, requests)
        return view

    def _registration(self, institution, registration):
        year = self.campus.period_label(institution, registration.academic_year_id)
        cohort = self.campus.cohort_label(institution, registration.cohort_id)
        return {'id': registration.id, 'state': registration.state, 'year': year.name if year else None,
                'cohort': cohort.name if cohort else None, 'registered_at': registration.registered_at,
                'cycle': registration.cycle}

    def _academics(self, institution, student, registrations, *, hide_marks):
        known = {r.id for r in of_present_cycle(registrations)}
        courses = distinct_courses(c for c in self.files.courses(student.id) if c.registration_id in known)
        percents = {} if hide_marks else {r.course_registration_id: r.percent for r in self.results.results_of_student(institution, student.id)}
        return {'marks_hidden': hide_marks, 'progress': progress(courses).__dict__,
                'courses': [{'code': c.code, 'title': c.title, 'semester': c.semester, 'credits': c.credits,
                             'state': c.state, 'percent': percents.get(c.id)} for c in courses]}

    @staticmethod
    def _finance(balances, *, with_amounts):
        view = {'up_to_date': not is_overdue(balances)}
        if with_amounts:
            view['balances'] = [{**b.__dict__, 'remaining_minor': b.remaining_minor} for b in balances]
        return view
