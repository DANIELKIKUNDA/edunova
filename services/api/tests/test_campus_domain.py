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


def test_nobody_grants_a_role_above_their_reach():
    import pytest
    from app.modules.campus.domain.model import CampusRole
    from app.modules.campus.domain.policies import ensure_can_assign_role
    ensure_can_assign_role(CampusRole.ADMIN, CampusRole.TEACHER)
    for actor, target in ((CampusRole.OWNER, CampusRole.OWNER), (CampusRole.ADMIN, CampusRole.RECTOR),
                          (CampusRole.FACULTY_ADMIN, CampusRole.AUDITOR)):
        with pytest.raises(PermissionError, match='campus_role_escalation_forbidden'):
            ensure_can_assign_role(actor, target)


def test_what_counts_as_active():
    from app.modules.campus.domain.model import InstitutionState, is_active_institution, is_active_membership
    from app.modules.campus.domain.policies import is_limited_to_own_units
    assert is_active_institution(InstitutionState.ACTIVE) and not is_active_institution(InstitutionState.SUSPENDED)
    assert is_active_membership(MembershipState.ACTIVE) and not is_active_membership(MembershipState.INVITED)
    assert is_limited_to_own_units(CampusRole.FACULTY_ADMIN) and not is_limited_to_own_units(CampusRole.ADMIN)
