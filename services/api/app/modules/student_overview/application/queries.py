"""The whole file of a student on one screen. Read side only: this context has no commands."""
from app.modules.student_overview.application.ports import (
    Attendance, CampusAccess, Documents, Money, PublishedResults, Requests, StudentFiles)
from app.modules.student_overview.domain.access import Section, ensure_readable
from app.modules.student_overview.domain.model import (
    EVENTS_SHOWN, REQUESTS_SHOWN, SEARCH_LIMIT, Balance, attendance_percent, attention_points, distinct_courses,
    is_overdue, is_registered, progress, search_text)


class StudentOverviewQueries:
    def __init__(self, campus: CampusAccess, files: StudentFiles, results: PublishedResults, attendance: Attendance,
                 money: Money, requests: Requests, documents: Documents, now):
        self.campus = campus
        self.files = files
        self.results = results
        self.attendance = attendance
        self.money = money
        self.requests = requests
        self.documents = documents
        self.now = now

    def _role(self, actor, institution):
        member = self.campus.active_member(institution, actor)
        if not member:
            raise PermissionError('campus_membership_required')
        return member.role

    def search(self, actor, institution, text):
        ensure_readable(self._role(actor, institution))
        found = self.files.search(institution, search_text(text), SEARCH_LIMIT + 1)
        return {'students': [self._card(institution, s) for s in found[:SEARCH_LIMIT]],
                'truncated': len(found) > SEARCH_LIMIT}

    def overview(self, actor, institution, student_id):
        role = self._role(actor, institution)
        student = self.files.file(institution, student_id)
        sections = ensure_readable(role, own_file=bool(student) and student.account_id == actor)
        if not student:
            raise ValueError('student_record_not_found')
        return self._assemble(institution, student, sections)

    def my_overview(self, actor, institution):
        role = self._role(actor, institution)
        sections = ensure_readable(role, own_file=True)
        student = self.files.file_of_account(institution, actor)
        if not student:
            raise ValueError('student_record_not_found')
        return self._assemble(institution, student, sections)

    def _card(self, institution, student):
        cohort = self.campus.cohort_label(institution, student.cohort_id)
        return {'id': student.id, 'matricule': student.matricule, 'state': student.state,
                'name': f'{student.given_names} {student.family_name}'.strip(),
                'cohort': cohort.name if cohort else None}

    def _assemble(self, institution, student, sections):
        """Only the sections the reader may see are even fetched."""
        registrations = self.files.registrations(institution, student.id)
        balances = requests = ()
        view = {'sections': sorted(s.value for s in sections), 'student': self._card(institution, student),
                'registrations': [self._registration(institution, r) for r in registrations]}
        if Section.CONTACTS in sections:
            view['contacts'] = {'phone': student.phone_number, 'email': student.email}
        if Section.ACADEMICS in sections:
            view['academics'] = self._academics(institution, student, registrations)
        if Section.ATTENDANCE in sections:
            view['attendance_percent'] = attendance_percent(
                self.attendance.statuses_of_student(institution, student.account_id))
        if sections & {Section.FINANCE, Section.FINANCE_STATUS}:
            balances = [Balance(*row) for row in self.money.balances(institution, student.id, self.now().date())]
            view['finance'] = self._finance(balances, with_amounts=Section.FINANCE in sections)
        if Section.REQUESTS in sections:
            requests = self.requests.of_student(institution, student.id, REQUESTS_SHOWN)
            view['requests'] = [r.__dict__ for r in requests]
        if Section.DOCUMENTS in sections:
            view['documents'] = [d.__dict__ for d in self.documents.of_student(institution, student.id)]
        if Section.HISTORY in sections:
            view['history'] = [e.__dict__ for e in self.files.recent_events(student.id, EVENTS_SHOWN)]
        view['attention'] = [p.__dict__ for p in attention_points(
            student_state=student.state, balances=balances, requests=requests,
            registered_this_year=is_registered(registrations, lambda year: self.campus.is_open_period(
                institution, year, self.now().date())))]
        return view

    def _registration(self, institution, registration):
        year = self.campus.period_label(institution, registration.academic_year_id)
        cohort = self.campus.cohort_label(institution, registration.cohort_id)
        return {'id': registration.id, 'state': registration.state, 'year': year.name if year else None,
                'cohort': cohort.name if cohort else None, 'registered_at': registration.registered_at}

    def _academics(self, institution, student, registrations):
        known = {r.id for r in registrations}
        courses = distinct_courses(c for c in self.files.courses(student.id) if c.registration_id in known)
        percents = {r.course_registration_id: r.percent for r in self.results.results_of_student(institution, student.id)}
        return {'progress': progress(courses).__dict__,
                'courses': [{'code': c.code, 'title': c.title, 'semester': c.semester, 'credits': c.credits,
                             'state': c.state, 'percent': percents.get(c.id)} for c in courses]}

    @staticmethod
    def _finance(balances, *, with_amounts):
        view = {'up_to_date': not is_overdue(balances)}
        if with_amounts:
            view['balances'] = [{**b.__dict__, 'remaining_minor': b.remaining_minor} for b in balances]
        return view
