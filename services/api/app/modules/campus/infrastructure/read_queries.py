from uuid import uuid4

from sqlalchemy import func, or_, select, update

from app.modules.campus.application.read_models import (
    AcademicUnitView, CohortView, EnrollmentView, InstitutionView, MembershipView)
from app.modules.campus.infrastructure.sqlalchemy_repo import (
    CohortRow, EnrollmentRow, InstitutionRow, MembershipRow, UnitRow)
from app.shared.infrastructure.views import view, views

ADMINISTRATOR_ROLES = ('admin', 'academic_admin', 'faculty_admin', 'rector')


class SqlCampusReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def units(self, institution_id):
        with self.sessions() as s:
            return views(AcademicUnitView, s.scalars(select(UnitRow).where(
                UnitRow.institution_id == institution_id, UnitRow.active == True)).all())

    def active_cohort_ids(self, institution_id, *, program_ids=None, cohort_ids=None, period_id=None):
        criteria = [CohortRow.institution_id == institution_id, CohortRow.active == True]
        if program_ids is not None:
            criteria.append(CohortRow.program_unit_id.in_(program_ids))
        if cohort_ids is not None:
            criteria.append(CohortRow.id.in_(cohort_ids))
        if period_id:
            criteria.append(CohortRow.academic_period_id == period_id)
        with self.sessions() as s:
            return tuple(s.scalars(select(CohortRow.id).where(*criteria)).all())

    def active_cohort(self, institution_id, cohort_id):
        with self.sessions() as s:
            return view(CohortView, s.scalar(select(CohortRow).where(
                CohortRow.institution_id == institution_id, CohortRow.id == cohort_id,
                CohortRow.active == True)))

    def active_enrollments(self, institution_id, cohort_ids):
        with self.sessions() as s:
            return views(EnrollmentView, s.scalars(select(EnrollmentRow).where(
                *self._enrolled(institution_id, cohort_ids))).all())

    def count_active_enrollments(self, institution_id, cohort_ids):
        with self.sessions() as s:
            return int(s.scalar(select(func.count()).select_from(EnrollmentRow).where(
                *self._enrolled(institution_id, cohort_ids))) or 0)

    def cohort_size(self, cohort_id):
        with self.sessions() as s:
            return int(s.scalar(select(func.count()).select_from(EnrollmentRow).where(
                EnrollmentRow.cohort_id == cohort_id, EnrollmentRow.active == True)) or 0)

    def member_ids(self, institution_id, cohort_ids):
        with self.sessions() as s:
            return sorted(s.scalars(select(EnrollmentRow.student_account_id).where(
                *self._enrolled(institution_id, cohort_ids)).distinct()).all())

    def overlap_counts(self, institution_id, target_cohort_ids, peer_cohort_ids):
        """(audience size, ((peer size, shared learners), ...)), computed in SQL.

        No learner identifier ever leaves the database.
        """
        with self.sessions() as s:
            audience = (select(EnrollmentRow.student_account_id).where(
                *self._enrolled(institution_id, target_cohort_ids)).distinct().subquery())
            members = (select(EnrollmentRow.cohort_id, EnrollmentRow.student_account_id).where(
                *self._enrolled(institution_id, peer_cohort_ids)).distinct().subquery())
            matched = members.outerjoin(audience, members.c.student_account_id == audience.c.student_account_id)
            counts = s.execute(select(members.c.cohort_id, func.count(),
                                      func.count(audience.c.student_account_id))
                               .select_from(matched).group_by(members.c.cohort_id)).all()
            size = int(s.scalar(select(func.count()).select_from(audience)) or 0)
        return size, tuple((peer, shared) for _, peer, shared in counts)

    def count_shared_members(self, institution_id, first_cohort_ids, second_cohort_ids):
        first, second = (select(EnrollmentRow.student_account_id).where(
            *self._enrolled(institution_id, ids)).distinct().subquery()
            for ids in (first_cohort_ids, second_cohort_ids))
        with self.sessions() as s:
            return int(s.scalar(select(func.count()).select_from(
                first.join(second, first.c.student_account_id == second.c.student_account_id))) or 0)

    @staticmethod
    def _enrolled(institution_id, cohort_ids):
        return (EnrollmentRow.institution_id == institution_id, EnrollmentRow.active == True,
                EnrollmentRow.cohort_id.in_(cohort_ids))


class SqlCampusPlatformAdapter:
    def __init__(self, sessions):
        self.sessions = sessions

    def institution(self, transaction, institution_id):
        return view(InstitutionView, transaction.get(InstitutionRow, institution_id))

    def institution_page(self, *, limit, offset, state=None, search=None):
        criteria = []
        if state:
            criteria.append(InstitutionRow.state == state)
        if search:
            term = search.strip().lower()
            criteria.append(or_(func.lower(InstitutionRow.name).contains(term),
                                func.lower(InstitutionRow.slug).contains(term)))
        with self.sessions() as s:
            total = s.scalar(select(func.count()).select_from(InstitutionRow).where(*criteria)) or 0
            rows = s.scalars(select(InstitutionRow).where(*criteria)
                             .order_by(InstitutionRow.name, InstitutionRow.id).limit(limit).offset(offset)).all()
            return total, views(InstitutionView, rows)

    def institution_counts(self):
        with self.sessions() as s:
            return dict(s.execute(select(InstitutionRow.state, func.count()).group_by(InstitutionRow.state)).all())

    def set_institution_state(self, transaction, institution_id, state, now):
        row = transaction.get(InstitutionRow, institution_id)
        row.state = state
        row.row_version += 1
        row.updated_at = now

    def administrators(self, institution_id):
        with self.sessions() as s:
            return views(MembershipView, s.scalars(select(MembershipRow).where(
                MembershipRow.institution_id == institution_id, MembershipRow.role.in_(ADMINISTRATOR_ROLES))
                .order_by(MembershipRow.account_id)).all())

    def membership(self, transaction, institution_id, account_id):
        return view(MembershipView, transaction.scalar(select(MembershipRow).where(
            MembershipRow.institution_id == institution_id, MembershipRow.account_id == account_id)))

    def invite(self, transaction, *, institution_id, account_id, role, invited_by, now):
        row = MembershipRow(id=str(uuid4()), institution_id=institution_id, account_id=account_id, role=role,
                            state='invited', unit_id=None, invited_by=invited_by, joined_at=None,
                            row_version=1, created_at=now, updated_at=now)
        transaction.add(row)
        return view(MembershipView, row)

    def reassign(self, transaction, membership_id, role, invited_by, now):
        row = transaction.get(MembershipRow, membership_id)
        row.role = role
        row.state = 'invited'
        row.joined_at = None
        row.invited_by = invited_by
        row.row_version += 1
        row.updated_at = now
        return view(MembershipView, row)

    def revoke(self, transaction, membership_id, expected_version, now):
        result = transaction.execute(update(MembershipRow).where(
            MembershipRow.id == membership_id, MembershipRow.row_version == expected_version)
            .values(state='revoked', row_version=expected_version + 1, updated_at=now))
        if result.rowcount != 1:
            return None
        row = transaction.get(MembershipRow, membership_id)
        transaction.refresh(row)
        return view(MembershipView, row)
