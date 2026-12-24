from datetime import UTC, date, datetime

import pytest

from app.modules.campus.domain.model import (
    AcademicPeriod, AcademicUnit, CampusRole, Membership, MembershipState, PeriodKind, UnitKind)

NOW = datetime(2026, 10, 8, tzinfo=UTC)


def test_unit_and_period_hierarchies():
    program = AcademicUnit('u', 'i', UnitKind.PROGRAM, 'n', 'C', None, True, 1, NOW, NOW)
    with pytest.raises(ValueError, match='campus_invalid_unit_hierarchy'):
        program.ensure_can_contain(UnitKind.DEPARTMENT)
    year = AcademicPeriod('p', 'i', PeriodKind.ACADEMIC_YEAR, 'n', date(2026, 9, 1), date(2027, 7, 1),
                          None, True, 1, NOW)
    with pytest.raises(ValueError, match='campus_period_outside_parent'):
        year.ensure_can_contain(PeriodKind.SEMESTER, date(2026, 8, 1), date(2027, 1, 1))


def test_owner_cannot_be_revoked_or_demoted():
    owner = Membership('m', 'i', 'a', CampusRole.OWNER, MembershipState.ACTIVE, None, 'a', NOW, 1, NOW, NOW)
    with pytest.raises(ValueError, match='campus_owner_cannot_be_revoked'):
        owner.change_state(MembershipState.REVOKED, 1, NOW)
    with pytest.raises(ValueError, match='campus_owner_role_immutable'):
        owner.change_role(CampusRole.ADMIN, 1, NOW)
