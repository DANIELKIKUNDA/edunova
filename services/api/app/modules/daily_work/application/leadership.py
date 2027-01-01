"""The key figures of the whole institution, for those who lead it. Read side only."""
from datetime import timedelta

from app.modules.access_control.application.contracts import Permission as P
from app.modules.daily_work.application.ports import (
    AdmissionFiles, Applications, Campaigns, CampusAccess, Courses, Money, StudentFiles)
from app.modules.daily_work.domain.model import (
    MONEY_DAYS_COMPARED, admissions_overview, money_overview, published_courses, students_overview)


class LeadershipDayQueries:
    def __init__(self, campus: CampusAccess, files: StudentFiles, applications: Applications,
                 admissions: AdmissionFiles, campaigns: Campaigns, courses: Courses, money: Money):
        self.campus = campus
        self.files = files
        self.applications = applications
        self.admissions = admissions
        self.campaigns = campaigns
        self.courses = courses
        self.money = money

    def of(self, institution, rights, now):
        """None unless the reports are open to the member for the whole institution. Totals only."""
        if not rights.allows(P.ANALYTICS_REPORTS):
            return None
        today = now.date()
        years, before = self.campus.open_year_ids(institution, today), self.campus.previous_year_id(institution, today)
        offerings = published_courses(self.courses.offerings_of_periods(
            institution, self.campus.current_period_ids(institution, today)))
        teachers = self.courses.teachers_of(institution, offerings)
        view = {
            'students': students_overview(self.files.registration_counts(institution, years, None),
                                          self.files.students_registered(institution, before) if before else None),
            'admissions': admissions_overview(self.applications.submitted(institution),
                                              self.campaigns.of_years(institution, years),
                                              self.admissions.admitted(institution)),
            'teaching': {'courses': len(offerings), 'teachers': len({a for some in teachers.values() for a in some})},
        }
        if rights.allows(P.FINANCE_VIEW):
            start = now - timedelta(days=MONEY_DAYS_COMPARED)
            view['money'] = money_overview(
                self.money.fees_of_years(institution, years),
                self.money.received_between(institution, start, now),
                self.money.received_between(institution, start - timedelta(days=MONEY_DAYS_COMPARED), start))
        return view
