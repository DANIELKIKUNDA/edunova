from sqlalchemy import select

from app.modules.teaching.application.read_models import OfferingView, TeachingSessionView, TopicView
from app.modules.teaching.infrastructure.sqlalchemy_repo import AssignmentRow, OfferingRow, SessionRow, SyllabusRow, TopicRow
from app.shared.infrastructure.views import chunks, view, views


class SqlTeachingReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def offering(self, institution_id, offering_id):
        return next(iter(self.offerings(institution_id, [offering_id])), None)

    def offerings(self, institution_id, offering_ids):
        with self.sessions() as s:
            return views(OfferingView, s.scalars(select(OfferingRow).where(
                OfferingRow.institution_id == institution_id, OfferingRow.id.in_(offering_ids))).all())

    def offering_ids(self, institution_id, period_id=None, cohort_id=None):
        with self.sessions() as s:
            return tuple(s.scalars(select(OfferingRow.id).where(
                *self._filtered(institution_id, None, period_id, cohort_id))).all())

    def cohort_ids(self, institution_id, *, offering_id=None, period_id=None, cohort_id=None):
        with self.sessions() as s:
            return tuple(s.scalars(select(OfferingRow.cohort_id).where(
                *self._filtered(institution_id, offering_id, period_id, cohort_id)).distinct()).all())

    def sessions_of(self, institution_id, offering_ids):
        with self.sessions() as s:
            return views(TeachingSessionView, s.scalars(select(SessionRow).where(
                SessionRow.institution_id == institution_id, SessionRow.offering_id.in_(offering_ids))).all())

    def taught_by(self, institution_id, account_id):
        """The published courses this teacher is in charge of."""
        with self.sessions() as s:
            return views(OfferingView, s.scalars(select(OfferingRow).join(
                AssignmentRow, AssignmentRow.offering_id == OfferingRow.id).where(
                OfferingRow.institution_id == institution_id, OfferingRow.state == 'published',
                AssignmentRow.teacher_account_id == account_id, AssignmentRow.active.is_(True))
                .order_by(OfferingRow.label, OfferingRow.id)))

    def offerings_of_periods(self, institution_id, period_ids):
        with self.sessions() as s:
            return views(OfferingView, s.scalars(select(OfferingRow).where(
                OfferingRow.institution_id == institution_id, OfferingRow.state != 'archived',
                OfferingRow.academic_period_id.in_(period_ids)).order_by(OfferingRow.label, OfferingRow.id)))

    def teachers_of(self, institution_id, offering_ids):
        """{course: accounts in charge of it}; a course nobody teaches is absent."""
        found = {}
        with self.sessions() as s:
            for part in chunks(sorted(offering_ids)):
                for offering, account in s.execute(select(AssignmentRow.offering_id, AssignmentRow.teacher_account_id).where(
                        AssignmentRow.institution_id == institution_id, AssignmentRow.active.is_(True),
                        AssignmentRow.offering_id.in_(part)).order_by(AssignmentRow.id)):
                    found.setdefault(offering, []).append(account)
        return found

    def followed_by_cohorts(self, institution_id, cohort_ids):
        with self.sessions() as s:
            return views(OfferingView, s.scalars(select(OfferingRow).where(
                OfferingRow.institution_id == institution_id, OfferingRow.state == 'published',
                OfferingRow.cohort_id.in_(cohort_ids)).order_by(OfferingRow.label, OfferingRow.id)))

    def lessons_between(self, institution_id, offering_ids, now, until):
        """Planned lessons not over yet, one going on included."""
        return self._planned_lessons(institution_id, offering_ids,
                                     SessionRow.ends_at > now, SessionRow.starts_at < until)

    def lessons_without_report(self, institution_id, offering_ids, now):
        """Over, neither cancelled nor written in the course logbook."""
        return self._planned_lessons(institution_id, offering_ids, SessionRow.ends_at <= now)

    def _planned_lessons(self, institution_id, offering_ids, *criteria):
        with self.sessions() as s:
            return views(TeachingSessionView, s.scalars(select(SessionRow).where(
                SessionRow.institution_id == institution_id, SessionRow.offering_id.in_(offering_ids),
                SessionRow.state == 'planned', *criteria).order_by(SessionRow.starts_at, SessionRow.id)))

    def topics(self, institution_id, offering_ids):
        with self.sessions() as s:
            return views(TopicView, s.scalars(select(TopicRow).join(SyllabusRow, TopicRow.syllabus_id == SyllabusRow.id)
                                              .where(SyllabusRow.institution_id == institution_id,
                                                     SyllabusRow.offering_id.in_(offering_ids))).all())

    @staticmethod
    def _filtered(institution_id, offering_id, period_id, cohort_id):
        criteria = [OfferingRow.institution_id == institution_id]
        if offering_id:
            criteria.append(OfferingRow.id == offering_id)
        if period_id:
            criteria.append(OfferingRow.academic_period_id == period_id)
        if cohort_id:
            criteria.append(OfferingRow.cohort_id == cohort_id)
        return criteria


class SqlTeachingSessionReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def session(self, transaction, institution_id, session_id):
        return view(TeachingSessionView, transaction.scalar(select(SessionRow).where(
            SessionRow.id == session_id, SessionRow.institution_id == institution_id)))

    def by_ids(self, institution_id, session_ids):
        found = []
        with self.sessions() as s:
            for part in chunks(session_ids):
                found += s.scalars(select(SessionRow).where(
                    SessionRow.institution_id == institution_id, SessionRow.id.in_(part))).all()
            return views(TeachingSessionView, sorted(found, key=lambda row: (row.starts_at, row.id)))

    def upcoming_planned_ids(self, institution_id, now):
        with self.sessions() as s:
            return tuple(s.scalars(select(SessionRow.id).where(*self._planned(institution_id),
                                                               SessionRow.ends_at > now)
                                   .order_by(SessionRow.starts_at, SessionRow.id)).all())

    def any_planned_ending_after(self, transaction, institution_id, session_ids, now):
        return self._any(transaction, institution_id, session_ids, SessionRow.ends_at > now)

    def any_planned_overlapping(self, transaction, institution_id, session_ids, starts_at, ends_at):
        return self._any(transaction, institution_id, session_ids,
                         SessionRow.starts_at < ends_at, SessionRow.ends_at > starts_at)

    def _any(self, transaction, institution_id, session_ids, *criteria):
        return any(transaction.scalar(select(SessionRow.id).where(
            *self._planned(institution_id), SessionRow.id.in_(part), *criteria).limit(1))
            for part in chunks(session_ids))

    @staticmethod
    def _planned(institution_id):
        return SessionRow.institution_id == institution_id, SessionRow.state == 'planned'
