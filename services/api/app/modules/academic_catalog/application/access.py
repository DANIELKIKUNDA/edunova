"""Read-only queries that the Academic catalog offers to the other contexts."""
from __future__ import annotations

from app.modules.academic_catalog.application.contracts import CourseRef, CurriculumRef
from app.modules.academic_catalog.domain.model import CurriculumState


class AcademicCatalogQueries:
    def __init__(self, repository):
        self.repository = repository

    def curriculum(self, institution_id: str, curriculum_id: str) -> CurriculumRef | None:
        x = self.repository.curriculum(institution_id, curriculum_id)
        if not x:
            return None
        return CurriculumRef(x.id, x.program_unit_id, x.effective_academic_year_id,
                             x.state == CurriculumState.PUBLISHED, x.code, x.title, x.version)

    def cohort_curriculum_id(self, institution_id: str, cohort_id: str) -> str | None:
        binding = self.repository.binding_for_cohort(institution_id, cohort_id)
        return binding.curriculum_id if binding else None

    def courses(self, curriculum_id: str) -> tuple[CourseRef, ...]:
        return tuple(CourseRef(c.id, c.semester, c.code, c.title, c.credits)
                     for c in self.repository.courses(curriculum_id))
