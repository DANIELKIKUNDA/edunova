"""What the cash office and the finance office have to do today. Read side only."""
from datetime import timedelta

from app.modules.access_control.application.contracts import Permission as P
from app.modules.daily_work.application.ports import (
    AccountNames, CampusAccess, Money, OnlinePayments, Registrations)
from app.modules.daily_work.domain.model import GAP_DAYS_SHOWN, overdue_summary, registrations_without_fees


class MoneyDayQueries:
    def __init__(self, campus: CampusAccess, money: Money, online: OnlinePayments,
                 registrations: Registrations, accounts: AccountNames):
        self.campus = campus
        self.money = money
        self.online = online
        self.registrations = registrations
        self.accounts = accounts

    def of(self, actor, institution, rights, now):
        """None for someone who has nothing to do with money."""
        if not rights.allows(P.FINANCE_VIEW):
            return None
        view = {'overdue': overdue_summary(self.money.overdue(institution, now.date()))}
        if rights.allows(P.FINANCE_CASH_OPEN):
            drawer = self.money.own_drawer(institution, actor)
            view['drawer'] = drawer.__dict__ if drawer else None
        if rights.allows(P.FINANCE_DRAWERS):
            view['drawers'] = self._drawers(actor, institution, now)
        if rights.allows(P.FINANCE_ASSESS):
            view['without_fees'] = self._without_fees(institution, now.date())
        if rights.allows(P.FINANCE_SCHEDULES_PUBLISH):
            view['draft_schedules'] = self.money.draft_schedules(institution)
        if rights.allows(P.FINANCE_ONLINE_VIEW):
            view['online'] = {'without_answer': self.online.without_answer(institution, now),
                              'in_disagreement': self.online.in_disagreement(institution)}
        return view

    def _drawers(self, actor, institution, now):
        """Colleagues' drawers only: one's own is shown apart."""
        still_open = [d for d in self.money.open_drawers(institution) if d.cashier_id != actor]
        gaps = self.money.drawers_with_gap(institution, now - timedelta(days=GAP_DAYS_SHOWN))
        names = self.accounts.names({d.cashier_id for d in (*still_open, *gaps)})
        named = lambda drawers: [{**d.__dict__, 'cashier': names.get(d.cashier_id, '')} for d in drawers]
        return {'open': named(still_open), 'gaps': named(gaps)}

    def _without_fees(self, institution, today):
        scopes = self.money.published_scopes(institution)
        if not scopes:
            return 0
        enrolled = self.registrations.enrolled(institution, self.campus.open_year_ids(institution, today))
        return registrations_without_fees(enrolled, scopes, self.money.registrations_with_fees(institution))
