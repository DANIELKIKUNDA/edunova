"""Read models this context publishes to other contexts (immutable, no tables)."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class InstitutionView:
    id: Any
    slug: Any
    name: Any
    legal_name: Any
    country_code: Any
    city: Any
    logo_url: Any
    state: Any
    row_version: Any
    created_by: Any
    created_at: Any
    updated_at: Any


@dataclass(frozen=True)
class MembershipView:
    id: Any
    institution_id: Any
    account_id: Any
    role: Any
    state: Any
    unit_id: Any
    invited_by: Any
    joined_at: Any
    row_version: Any
    created_at: Any
    updated_at: Any


@dataclass(frozen=True)
class AcademicUnitView:
    id: Any
    institution_id: Any
    kind: Any
    name: Any
    code: Any
    parent_id: Any
    active: Any
    row_version: Any
    created_at: Any
    updated_at: Any


@dataclass(frozen=True)
class CohortView:
    id: Any
    institution_id: Any
    program_unit_id: Any
    academic_period_id: Any
    name: Any
    level: Any
    active: Any
    row_version: Any
    created_at: Any
    updated_at: Any


@dataclass(frozen=True)
class EnrollmentView:
    id: Any
    institution_id: Any
    cohort_id: Any
    student_account_id: Any
    active: Any
    created_at: Any
