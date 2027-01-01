"""What other contexts may ask about course delivery."""
from typing import Protocol

from app.modules.academic_delivery.application.read_models import OfferingCurriculumLinkView, PublishedResultView


class AcademicDeliveryReads(Protocol):
    def offering_link(self, institution_id: str, offering_id: str) -> OfferingCurriculumLinkView | None: ...

    def results_of_student(self, institution_id: str, student_id: str) -> tuple[PublishedResultView, ...]: ...

    def attempts_of_student(self, institution_id: str, student_id: str) -> tuple[PublishedResultView, ...]: ...

    def results_of_offering(self, institution_id: str, offering_id: str, curriculum_course_id: str,
                            accounts=None) -> tuple[PublishedResultView, ...]: ...
