"""The day of work on one screen. Read side only: this context has no commands."""
from app.modules.access_control.application.contracts import Permission as P
from app.modules.access_control.application.ports import AccessRights
from app.modules.daily_work.application.money import MoneyDayQueries
from app.modules.daily_work.application.ports import (
    AdmissionFiles, Applications, Campaigns, CampusAccess, FollowUp, Requests, StudentFiles)
from app.modules.daily_work.application.faculty import FacultyDayQueries
from app.modules.daily_work.application.leadership import LeadershipDayQueries
from app.modules.daily_work.application.learning import StudentDayQueries
from app.modules.daily_work.application.teaching import TeacherDayQueries
from app.modules.daily_work.domain.model import (
    REQUESTS_IN_QUEUE, REQUESTS_ON_FIRST_SCREEN, STUDENTS_ON_FIRST_SCREEN, applications_waiting,
    ensure_may_open_queue, ensure_member, is_learner, registrations_waiting, request_counts, somewhere,
    students_to_contact)


class DailyWorkQueries:
    def __init__(self, campus: CampusAccess, applications: Applications, admissions: AdmissionFiles,
                 campaigns: Campaigns, requests: Requests, files: StudentFiles, follow_up: FollowUp,
                 rights: AccessRights, now, teaching: TeacherDayQueries, learning: StudentDayQueries,
                 money: MoneyDayQueries, faculty: FacultyDayQueries,
                 leadership: LeadershipDayQueries):
        self.leadership = leadership
        self.faculty = faculty
        self.money = money
        self.teaching = teaching
        self.learning = learning
        self.campus = campus
        self.applications = applications
        self.admissions = admissions
        self.campaigns = campaigns
        self.requests = requests
        self.files = files
        self.follow_up = follow_up
        self.rights = rights
        self.now = now

    def _member(self, actor, institution):
        member = self.campus.active_member(institution, actor)
        ensure_member(member)
        return member

    def _rights(self, actor, institution):
        self._member(actor, institution)
        return self.rights.rights_of(institution, actor)

    def today(self, actor, institution):
        """Only what the member may treat is read; a subject they may not see is absent."""
        now = self.now()
        day = now.date()
        view = {'date': day}
        if is_learner(self._member(actor, institution).role):
            return {**view, 'learning': self.learning.of(actor, institution, now)}
        rights = self._rights(actor, institution)
        if overview := self.leadership.of(institution, rights, now):
            view['overview'] = overview
        if teaching := self.teaching.of(actor, institution, rights, now):
            view['teaching'] = teaching
        courses = self.faculty.courses_of(institution, rights.units_for(P.COURSES_VIEW_ALL), now)
        if courses is not None:
            view['courses'] = courses
        juries = self.faculty.juries_of(actor, institution, rights.units_for(P.JURY_VIEW))
        if juries is not None:
            view['juries'] = juries
        if money := self.money.of(actor, institution, rights, now):
            view['money'] = self._with_names(institution, money)
        if somewhere(units := rights.units_for(P.ADMISSIONS_VIEW)):
            view['admissions'] = applications_waiting(
                self.applications.submitted(institution), self.admissions.stages(institution),
                self.campaigns.programmes(institution), units, day)
        if rights.allows(P.REQUESTS_VIEW):
            view['requests'] = {**request_counts(self.requests.open_counts(institution)),
                                'items': self._requests(institution, REQUESTS_ON_FIRST_SCREEN)}
        if somewhere(units := rights.units_for(P.RECORDS_VIEW)):
            years = self.campus.open_year_ids(institution, day)
            if years:
                view['registrations'] = registrations_waiting(
                    self.files.registration_counts(institution, years, units),
                    self.campus.cohort_names(institution))
        if rights.allows_somewhere(P.SUCCESS_VIEW):
            view['follow_up'] = self._follow_up(actor, institution, rights)
        return view

    def request_queue(self, actor, institution):
        ensure_may_open_queue(self._rights(actor, institution).allows(P.REQUESTS_VIEW))
        return {'counts': request_counts(self.requests.open_counts(institution)),
                'items': self._requests(institution, REQUESTS_IN_QUEUE)}

    def _requests(self, institution, limit):
        requests = self.requests.open(institution, limit)
        people = self._people(institution, (r.student_id for r in requests))
        return [{**r.__dict__, 'student': people.get(r.student_id)} for r in requests]

    def _follow_up(self, actor, institution, rights):
        cases = self.follow_up.open_cases(institution)
        mine = self.teaching.cohorts(actor, institution) if rights.allows_in_own_courses(P.SUCCESS_VIEW) else frozenset()
        found = students_to_contact(cases, self.files.files(institution, {c.student_id for c in cases}),
                                    rights.units_for(P.SUCCESS_VIEW), actor, mine)
        shown = found[:STUDENTS_ON_FIRST_SCREEN]
        people = self._people(institution, (c.student_id for c in shown))
        return {'students': len(found),
                'items': [{'id': c.id, 'student_id': c.student_id, 'category': c.category, 'severity': c.severity,
                           'description': c.description, 'created_at': c.created_at,
                           'student': people[c.student_id]} for c in shown]}

    def _with_names(self, institution, money):
        lines = money['overdue']['items']
        people = self._people(institution, (line['student_id'] for line in lines))
        return {**money, 'overdue': {**money['overdue'], 'items': [
            {**line, 'student': people.get(line['student_id'])} for line in lines]}}

    def _people(self, institution, student_ids):
        files = self.files.files(institution, set(student_ids))
        cohorts = self.campus.cohort_names(institution) if files else {}
        return {s.id: {'id': s.id, 'name': f'{s.given_names} {s.family_name}'.strip(), 'matricule': s.matricule,
                       'cohort': cohorts.get(s.cohort_id)} for s in files.values()}
