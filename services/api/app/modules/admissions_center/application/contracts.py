"""Published language of the Admissions center context."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class AdmittedApplicant:
    review_id: str
    application_id: str
    account_id: str
    program_unit_id: str | None
    curriculum_id: str | None
    academic_year_id: str | None
    given_names: str
    family_name: str
    birth_date: date | None
    nationality_code: str | None
    email: str | None
    phone_number: str | None
