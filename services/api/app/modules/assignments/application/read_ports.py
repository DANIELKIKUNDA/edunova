"""What other contexts may ask about assignments and submissions."""
from typing import Protocol


class AssignmentReads(Protocol):
    def released(self, institution_id: str, offering_ids) -> tuple: ...

    def submitted(self, institution_id: str, assignment_ids) -> tuple: ...
