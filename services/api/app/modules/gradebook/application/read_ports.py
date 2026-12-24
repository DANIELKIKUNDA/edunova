"""What other contexts may ask about gradebooks."""
from typing import Protocol

from app.modules.gradebook.application.read_models import GradebookView, GradeComponentView, GradeMarkView


class GradebookReads(Protocol):
    def of_offering(self, institution_id: str, offering_id: str) -> GradebookView | None: ...

    def components(self, institution_id: str, gradebook_id: str, kinds) -> tuple[GradeComponentView, ...]: ...

    def marks(self, institution_id: str, gradebook_id: str, component_ids,
              accounts=None) -> tuple[GradeMarkView, ...]: ...
